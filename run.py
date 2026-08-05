#!/usr/bin/env python3
"""CLI chạy hệ multi-agent.

    python run.py --all                  # chạy 50 case (hybrid LLM + tool)
    python run.py --case EC_001          # chạy 1 case
    python run.py --all --no-llm         # baseline deterministic thuần
    python run.py --all --baseline       # ghi vào output_baseline/ để đo drift
    python run.py --compare              # so output/ với output_baseline/

Ghi ra: output/EC_xxx.json, logging/trace.jsonl (ghi đè), logging/metadata.json
"""
from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

from src import config
from src.agents.coordinator import build_system, write_output
from src.bus import TraceWriter
from src.config import (
    BASELINE_DIR,
    FRAMEWORK,
    INPUT_DIR,
    LOG_DIR,
    METADATA_PATH,
    MODEL_NAME,
    MODEL_PARAMS_B,
    MODEL_PROVIDER,
    OUTPUT_DIR,
    SEED,
    TEMPERATURE,
    TRACE_PATH,
)
from src.data_store import get_store
from src.llm.client import get_client


# ---------------------------------------------------------------- helpers
def load_cases(only: List[str] | None = None) -> List[Dict[str, Any]]:
    paths = sorted(INPUT_DIR.glob("EC_*.json"))
    cases = []
    for p in paths:
        if only and p.stem not in only:
            continue
        with open(p, "r", encoding="utf-8") as fh:
            cases.append(json.load(fh))
    return cases


def write_metadata(stats: Dict[str, Any]) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    meta = {
        "project": "K4-Day9-Multi-Agent-A2A",
        "plan": "PLAN A — Hybrid: LLM Agent Shell + Deterministic Tool Core",
        "policy_version": config.POLICY_VERSION,
        "model": {
            "name": MODEL_NAME,
            "parameter_size_b": MODEL_PARAMS_B,
            "provider": MODEL_PROVIDER,
            "hosting": "local",
            "temperature": TEMPERATURE,
            "seed": SEED,
            "shared_by_agents": [
                "coordinator",
                "customer_agent",
                "order_agent",
                "payment_agent",
                "delivery_agent",
                "policy_agent",
                "verifier_agent",
            ],
        },
        "framework": FRAMEWORK,
        "runtime": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "llm_enabled": stats.get("llm_enabled"),
            "wall_clock_seconds": stats.get("elapsed_s"),
            "cases_processed": stats.get("n_cases"),
            "llm_calls": stats.get("llm_calls"),
            "llm_failures": stats.get("llm_failures"),
        },
        "results": {
            "primary_issue_distribution": stats.get("distribution"),
            "cases_with_verifier_violations": stats.get("n_violations"),
            "cases_with_policy_drift": stats.get("n_drift"),
        },
        "config": {
            "category_language": config.CATEGORY_LANG,
            "confidence_by_issue": config.CONFIDENCE_BY_ISSUE,
            "reconcile_tolerance_brl": config.RECONCILE_TOLERANCE_BRL,
        },
        "artifacts": {
            "trace": str(TRACE_PATH.relative_to(config.ROOT_DIR)),
            "output_dir": str(OUTPUT_DIR.relative_to(config.ROOT_DIR)),
        },
    }
    with open(METADATA_PATH, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def compare_dirs(a: Path, b: Path) -> int:
    """So từng field giữa 2 thư mục output. Trả số case lệch."""
    diffs = 0
    for p in sorted(a.glob("EC_*.json")):
        q = b / p.name
        if not q.exists():
            print(f"[MISSING] {q}")
            diffs += 1
            continue
        with open(p, encoding="utf-8") as fa, open(q, encoding="utf-8") as fb:
            if json.load(fa) != json.load(fb):
                print(f"[DIFF] {p.name}")
                diffs += 1
    print(f"\nDrift: {diffs} case lệch giữa {a.name}/ và {b.name}/")
    return diffs


# ---------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(description="Multi-agent EC dispute resolution (Plan A)")
    ap.add_argument("--all", action="store_true", help="chạy toàn bộ input/")
    ap.add_argument("--case", action="append", help="chạy 1 hoặc nhiều case, vd --case EC_001")
    ap.add_argument("--no-llm", action="store_true", help="bypass LLM, chỉ tool deterministic")
    ap.add_argument("--strict-llm", action="store_true", help="không fallback khi LLM lỗi")
    ap.add_argument("--baseline", action="store_true", help="ghi vào output_baseline/")
    ap.add_argument("--compare", action="store_true", help="so output/ với output_baseline/")
    ap.add_argument("--no-parallel", action="store_true", help="tắt fan-out song song tầng 1")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    if args.compare:
        return 1 if compare_dirs(OUTPUT_DIR, BASELINE_DIR) else 0

    if not args.all and not args.case:
        ap.error("cần --all hoặc --case EC_xxx")

    config.STRICT_LLM = args.strict_llm
    config.TIER1_PARALLEL = not args.no_parallel
    llm_enabled = not args.no_llm

    out_dir = BASELINE_DIR if args.baseline else OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    print("[1/4] Nạp 7 CSV vào data store...", flush=True)
    get_store()
    print(f"      xong sau {time.perf_counter() - t0:.2f}s", flush=True)

    if llm_enabled:
        ok = get_client().health()
        print(f"[2/4] Ollama {config.OLLAMA_HOST}: {'OK' if ok else 'KHÔNG PHẢN HỒI'}", flush=True)
        if not ok and args.strict_llm:
            print("      --strict-llm bật mà Ollama không phản hồi -> dừng.")
            return 2
        if not ok:
            print("      -> sẽ tự fallback deterministic ở từng agent.", flush=True)
    else:
        print("[2/4] LLM tắt (--no-llm): chạy deterministic thuần.", flush=True)

    cases = load_cases(args.case)
    if not cases:
        print("Không tìm thấy case nào trong input/")
        return 2

    print(f"[3/4] Xử lý {len(cases)} case...", flush=True)
    distribution: Dict[str, int] = {}
    n_violations = 0
    n_drift = 0
    failed: List[str] = []

    with TraceWriter(TRACE_PATH) as tracer:
        coordinator = build_system(llm_enabled=llm_enabled, tracer=tracer)
        for idx, case in enumerate(cases, 1):
            case_id = case["case_id"]
            try:
                res = coordinator.process_case(case)
            except Exception as exc:  # noqa: BLE001
                failed.append(case_id)
                print(f"  [{idx:>2}/{len(cases)}] {case_id}  LỖI: {exc}", flush=True)
                continue

            write_output(case_id, res["output"], out_dir)
            meta = res["meta"]
            issue = meta["primary_issue"]
            distribution[issue] = distribution.get(issue, 0) + 1
            if meta["violations"]:
                n_violations += 1
            if meta["policy_drift"]:
                n_drift += 1

            if not args.quiet:
                flags = []
                if meta["violations"]:
                    flags.append(f"violations={len(meta['violations'])}")
                if meta["policy_drift"]:
                    flags.append(f"drift={meta['policy_drift']}")
                suffix = ("  " + " ".join(flags)) if flags else ""
                print(f"  [{idx:>2}/{len(cases)}] {case_id}  {issue}{suffix}", flush=True)

    elapsed = round(time.perf_counter() - t0, 2)
    client = get_client()
    write_metadata(
        {
            "llm_enabled": llm_enabled,
            "elapsed_s": elapsed,
            "n_cases": len(cases) - len(failed),
            "llm_calls": client.calls,
            "llm_failures": client.failures,
            "distribution": dict(sorted(distribution.items(), key=lambda kv: -kv[1])),
            "n_violations": n_violations,
            "n_drift": n_drift,
        }
    )

    print(f"\n[4/4] Xong trong {elapsed}s -> {out_dir}")
    print(f"      trace:    {TRACE_PATH}")
    print(f"      metadata: {METADATA_PATH}")
    print("      phân bố primary issue:")
    for k, v in sorted(distribution.items(), key=lambda kv: -kv[1]):
        print(f"        {k:<26} {v}")
    if n_violations:
        print(f"      !! {n_violations} case còn violation của verifier")
    if n_drift:
        print(f"      !! {n_drift} case LLM lệch baseline (đã dùng baseline)")
    if failed:
        print(f"      !! case lỗi: {', '.join(failed)}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

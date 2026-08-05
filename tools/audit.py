#!/usr/bin/env python3
"""Audit output/ — in phân bố primary issue và đối chiếu kỳ vọng §0.1 của PLAN A.

    python tools/audit.py
    python tools/audit.py --dir output_baseline
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.schema import SECONDARY_ISSUE_ORDER, validate_output  # noqa: E402

EXPECTED_DISTRIBUTION = {
    "late_delivery_seller": 10,
    "late_delivery_logistics": 10,
    "canceled_order_paid": 8,
    "valid_split_payment": 8,
    "unsupported_late_claim": 8,
    "unavailable_order_paid": 6,
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="output")
    args = ap.parse_args()

    out_dir = ROOT / args.dir
    files = sorted(out_dir.glob("EC_*.json"))
    print(f"Thư mục: {out_dir}  |  {len(files)} file\n")
    if len(files) != 50:
        print(f"!! CẢNH BÁO: cần đúng 50 file, đang có {len(files)}\n")

    dist = Counter()
    sec_count = Counter()
    schema_errors = []
    null_block_cases = []
    reconciled_false = []
    refund_total = 0.0

    for f in files:
        with open(f, encoding="utf-8") as fh:
            data = json.load(fh)
        try:
            validate_output(data)
        except Exception as exc:  # noqa: BLE001
            schema_errors.append((f.name, str(exc)[:200]))

        ca = data.get("case_assessment", {})
        dist[ca.get("primary_issue")] += 1
        for s in ca.get("secondary_issues", []):
            sec_count[s] += 1

        pr = data.get("payment_reconciliation", {})
        if pr.get("item_total_brl") is None:
            null_block_cases.append(data["case_id"])
        if pr.get("reconciled") is False:
            reconciled_false.append(data["case_id"])

        refund_total += data.get("financial_resolution", {}).get("recommended_refund_brl", 0.0)

    print("PHÂN BỐ PRIMARY ISSUE")
    print(f"{'issue':<28}{'thực tế':>9}{'kỳ vọng':>10}{'':>4}")
    ok = True
    for issue, exp in sorted(EXPECTED_DISTRIBUTION.items(), key=lambda kv: -kv[1]):
        got = dist.get(issue, 0)
        mark = "OK" if got == exp else "SAI"
        ok &= got == exp
        print(f"{issue:<28}{got:>9}{exp:>10}   {mark}")
    unknown = set(dist) - set(EXPECTED_DISTRIBUTION)
    for u in unknown:
        ok = False
        print(f"{str(u):<28}{dist[u]:>9}{'-':>10}   LẠ")
    print(f"{'TỔNG':<28}{sum(dist.values()):>9}{50:>10}\n")

    print("SECONDARY ISSUES")
    for s in SECONDARY_ISSUE_ORDER:
        print(f"  {s:<24}{sec_count.get(s, 0):>4}")
    print()

    print(f"Case khối null (không item row): {len(null_block_cases)} -> {null_block_cases}")
    print("  kỳ vọng §0.2: 6 case (EC_012, EC_031, EC_033, EC_034, EC_035, EC_043)")
    if reconciled_false:
        print(f"!! reconciled=false ở {reconciled_false} — theo §0.2 đây CHẮC CHẮN là bug")
    else:
        print("reconciled=false: 0 case (đúng kỳ vọng)")
    print(f"\nTổng refund đề xuất: {round(refund_total, 2)} BRL")

    if schema_errors:
        print(f"\n!! {len(schema_errors)} file sai schema:")
        for name, err in schema_errors[:10]:
            print(f"   {name}: {err}")
        return 1

    print("\nSchema: 100% hợp lệ" if files else "")
    return 0 if (ok and not schema_errors) else 1


if __name__ == "__main__":
    raise SystemExit(main())

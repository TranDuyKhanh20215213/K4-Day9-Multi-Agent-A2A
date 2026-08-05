from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ecommerce_agents.pipeline import DisputeResolutionPipeline
from ecommerce_agents.llm import ModelConfigurationError


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Olist dispute resolution multi-agent pipeline.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--input-dir", type=Path, default=ROOT / "input")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "output")
    parser.add_argument("--logging-dir", type=Path, default=ROOT / "logging")
    parser.add_argument(
        "--case-id",
        action="append",
        help="Process only the specified case ID; may be repeated.",
    )
    parser.add_argument(
        "--no-model",
        action="store_true",
        help="Skip API calls for offline pipeline verification.",
    )
    args = parser.parse_args()

    try:
        pipeline = DisputeResolutionPipeline(args.root, use_model=not args.no_model)
    except ModelConfigurationError as exc:
        parser.error(str(exc))
    summary = pipeline.run_all(
        args.input_dir,
        args.output_dir,
        args.logging_dir,
        set(args.case_id) if args.case_id else None,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if summary["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

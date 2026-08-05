from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ecommerce_agents.verifier import VerifierAgent
from ecommerce_agents.datastore import DataStore
from ecommerce_agents.agents import (
    CustomerAgent,
    DeliveryAgent,
    EvidenceAgent,
    OrderProductAgent,
    PaymentAgent,
    secondary_issues,
)
from ecommerce_agents.pipeline import DisputeResolutionPipeline
from ecommerce_agents.policy import PolicyAgent


def build_expected_output(case: dict, store: DataStore) -> dict:
    order_id = case["customer_request"]["claimed_order_id"]
    bundle = store.get_order_bundle(order_id)
    customer = CustomerAgent().run(bundle, store)
    order_product = OrderProductAgent().run(bundle, store)
    payment = PaymentAgent().run(bundle, order_product)
    delivery = DeliveryAgent().run(bundle, order_product)
    policy_context = {
        "case": case,
        "order": bundle["order"] or {},
        "customer": customer,
        "order_product": order_product,
        "payment": payment,
        "delivery": delivery,
    }
    policy = PolicyAgent().run(
        policy_context,
        secondary_issues(customer, order_product, payment),
    )
    expected = DisputeResolutionPipeline._build_output(
        case["case_id"],
        order_id,
        customer,
        order_product,
        payment,
        delivery,
        policy,
    )
    expected["evidence_ids"] = EvidenceAgent().run(bundle, order_product, payment, policy)
    return expected


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate generated output JSON files.")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "output")
    args = parser.parse_args()

    store = DataStore(ROOT / "data")
    verifier = VerifierAgent(store)
    json_files = sorted(args.output_dir.glob("EC_*.json"))
    errors: dict[str, list[str]] = {}

    expected_names = {f"EC_{index:03d}.json" for index in range(1, 51)}
    actual_names = {path.name for path in json_files}
    missing = sorted(expected_names - actual_names)
    extra = sorted(actual_names - expected_names)
    if missing:
        errors["_missing_files"] = missing
    if extra:
        errors["_extra_files"] = extra

    for path in json_files:
        try:
            output = json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            errors[path.name] = [f"invalid json: {exc}"]
            continue
        case_errors = verifier.run(output)
        input_path = ROOT / "input" / path.name
        if not input_path.exists():
            case_errors.append("missing matching input file")
        else:
            case = json.loads(input_path.read_text(encoding="utf-8-sig"))
            expected = build_expected_output(case, store)
            expected["case_assessment"]["confidence"] = output.get("case_assessment", {}).get("confidence")
            if output != expected:
                case_errors.append("output differs from input/CSV/policy-derived expected result")
        if case_errors:
            errors[path.name] = case_errors

    summary = {
        "output_file_count": len(json_files),
        "valid": not errors,
        "errors": errors,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())

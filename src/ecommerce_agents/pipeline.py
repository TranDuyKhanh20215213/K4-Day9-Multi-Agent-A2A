from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .agents import (
    CoordinatorAgent,
    CustomerAgent,
    DeliveryAgent,
    EvidenceAgent,
    OrderProductAgent,
    PaymentAgent,
    RetrievalAgent,
    WriterAgent,
    secondary_issues,
)
from .datastore import DataStore
from .llm import GroqPolicyModel, MODEL_NAME, MODEL_PARAMETER_SIZE
from .policy import PolicyAgent
from .verifier import VerifierAgent


class TraceLogger:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("w", encoding="utf-8")

    def write(self, case_id: str, agent: str, event: str, payload: dict[str, Any]) -> None:
        record = {
            "timestamp": datetime.utcnow().isoformat(timespec="seconds") + "Z",
            "case_id": case_id,
            "agent": agent,
            "event": event,
            "payload": payload,
        }
        self.handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        self.handle.flush()

    def close(self) -> None:
        self.handle.close()


class DisputeResolutionPipeline:
    def __init__(self, root_dir: Path, use_model: bool = True):
        self.root_dir = root_dir
        self.store = DataStore(root_dir / "data")
        self.coordinator_agent = CoordinatorAgent()
        self.retrieval_agent = RetrievalAgent()
        self.customer_agent = CustomerAgent()
        self.order_product_agent = OrderProductAgent()
        self.payment_agent = PaymentAgent()
        self.delivery_agent = DeliveryAgent()
        self.model = GroqPolicyModel.from_root(root_dir) if use_model else None
        self.policy_agent = PolicyAgent(self.model)
        self.evidence_agent = EvidenceAgent()
        self.verifier_agent = VerifierAgent(self.store)
        self.writer_agent = WriterAgent()

    def run_all(
        self,
        input_dir: Path,
        output_dir: Path,
        logging_dir: Path,
        case_ids: set[str] | None = None,
    ) -> dict[str, Any]:
        output_dir.mkdir(parents=True, exist_ok=True)
        logging_dir.mkdir(parents=True, exist_ok=True)
        trace = TraceLogger(logging_dir / "trace.jsonl")
        summary = {"processed": 0, "errors": 0, "model_statuses": {}, "cases": []}
        try:
            for input_path in sorted(input_dir.glob("EC_*.json")):
                if case_ids and input_path.stem not in case_ids:
                    continue
                result = self.run_case(input_path, output_dir, trace)
                summary["processed"] += 1
                summary["cases"].append(result)
                if result["errors"]:
                    summary["errors"] += 1
                model_status = result["model_status"]
                summary["model_statuses"][model_status] = summary["model_statuses"].get(model_status, 0) + 1
        finally:
            trace.close()

        self._write_metadata(logging_dir, summary)
        return summary

    def run_case(self, input_path: Path, output_dir: Path, trace: TraceLogger) -> dict[str, Any]:
        case = json.loads(input_path.read_text(encoding="utf-8-sig"))
        case_id = case["case_id"]
        plan = self.coordinator_agent.run(case)
        order_id = plan["claimed_order_id"]
        trace.write(case_id, self.coordinator_agent.name, "plan_created", plan)

        trace.write(case_id, self.retrieval_agent.name, "action_started", {
            "action": "get_order_bundle",
            "input": {"order_id": order_id},
        })
        bundle = self.retrieval_agent.run(order_id, self.store)
        trace.write(case_id, self.retrieval_agent.name, "observation_created", {
            "order_found": bundle["order"] is not None,
            "item_rows": len(bundle["items"]),
            "payment_rows": len(bundle["payments"]),
            "reasoning_summary": "The order bundle is the shared verified evidence base for all domain agents.",
        })

        trace.write(case_id, self.customer_agent.name, "action_started", {"action": "lookup_customer_history"})
        customer = self.customer_agent.run(bundle, self.store)
        trace.write(case_id, self.customer_agent.name, "observation_created", {
            "customer_unique_id": customer["customer_unique_id"],
            "related_order_count": len(customer["related_order_ids"]),
            "reasoning_summary": "Related orders are customer context only and are not affected entities.",
        })

        trace.write(case_id, self.order_product_agent.name, "action_started", {"action": "inspect_order_items"})
        order_product = self.order_product_agent.run(bundle, self.store)
        trace.write(case_id, self.order_product_agent.name, "observation_created", {
            "item_count": len(order_product["item_ids"]),
            "seller_count": len(order_product["seller_ids"]),
            "category_count": len(order_product["category_names"]),
            "flags": order_product["flags"],
            "reasoning_summary": "Items determine affected products, sellers, categories, and multi-entity flags.",
        })

        trace.write(case_id, self.payment_agent.name, "action_started", {"action": "reconcile_payment_rows"})
        payment = self.payment_agent.run(bundle, order_product)
        trace.write(case_id, self.payment_agent.name, "observation_created", {
            "payment_total_brl": payment["payment_total_brl"],
            "expected_total_brl": payment["expected_total_brl"],
            "reconciled": payment["reconciled"],
            "reasoning_summary": "Payment rows are reconciled against item plus freight totals within 0.10 BRL.",
        })

        trace.write(case_id, self.delivery_agent.name, "action_started", {"action": "compare_delivery_timestamps"})
        delivery = self.delivery_agent.run(bundle, order_product)
        trace.write(case_id, self.delivery_agent.name, "observation_created", {
            "delivery_variance_hours": delivery["delivery_variance_hours"],
            "late_handoff_seller_ids": delivery["late_handoff_seller_ids"],
            "reasoning_summary": "Delivery variance establishes lateness; seller handoff variance assigns seller versus logistics responsibility.",
        })

        sec_issues = secondary_issues(customer, order_product, payment)
        policy_context = {
            "case": case,
            "order": bundle["order"] or {},
            "customer": customer,
            "order_product": order_product,
            "payment": payment,
            "delivery": delivery,
        }
        trace.write(case_id, self.policy_agent.name, "action_started", {
            "action": "reason_over_verified_facts_and_apply_policy",
            "model": MODEL_NAME if self.model else None,
        })
        policy = self.policy_agent.run(policy_context, sec_issues)
        model_audit = policy["_model_audit"]
        trace.write(case_id, self.policy_agent.name, "decision_completed", {
            "primary_issue": policy["case_assessment"]["primary_issue"],
            "secondary_issues": sec_issues,
            "refund": policy["financial_resolution"]["recommended_refund_brl"],
            "matched_policy_rule": policy["_matched_policy_rule"],
            "model": MODEL_NAME if self.model else None,
            "model_status": model_audit["status"],
            "model_primary_issue": model_audit["primary_issue"],
            "model_root_cause": model_audit["root_cause"],
            "model_recommended_action": model_audit["recommended_action"],
            "model_reasoning_summary": model_audit["rationale"],
            "model_usage": model_audit["usage"],
        })

        output = self._build_output(case_id, order_id, customer, order_product, payment, delivery, policy)
        trace.write(case_id, self.evidence_agent.name, "action_started", {"action": "collect_verifiable_evidence_ids"})
        output["evidence_ids"] = self.evidence_agent.run(bundle, order_product, payment, policy)
        trace.write(case_id, self.evidence_agent.name, "evidence_completed", {
            "evidence_count": len(output["evidence_ids"]),
        })

        trace.write(case_id, self.verifier_agent.name, "action_started", {"action": "validate_output_contract"})
        errors = self.verifier_agent.run(output)
        trace.write(case_id, self.verifier_agent.name, "verification_completed", {
            "verdict": "pass" if not errors else "fail",
            "errors": errors,
            "reasoning_summary": "Only schema-valid, internally consistent output may be written.",
        })

        output_path = output_dir / input_path.name
        if errors:
            trace.write(case_id, self.writer_agent.name, "output_rejected", {
                "path": str(output_path),
                "write_authorized": False,
                "errors": errors,
            })
        else:
            self.writer_agent.run(output_path, output)
            trace.write(case_id, self.writer_agent.name, "output_written", {
                "path": str(output_path),
                "write_authorized": True,
                "errors": [],
            })
        return {
            "case_id": case_id,
            "output_path": str(output_path),
            "errors": errors,
            "model_status": model_audit["status"],
        }

    @staticmethod
    def _build_output(
        case_id: str,
        order_id: str,
        customer: dict[str, Any],
        order_product: dict[str, Any],
        payment: dict[str, Any],
        delivery: dict[str, Any],
        policy: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "case_id": case_id,
            "case_assessment": policy["case_assessment"],
            "affected_entities": {
                "order_ids": [order_id],
                "item_ids": order_product["item_ids"][:5],
                "seller_ids": order_product["seller_ids"][:3],
                "payment_ids": payment["payment_ids"][:5],
            },
            "customer_context": customer,
            "product_context": {
                "product_ids": order_product["product_ids"][:5],
                "category_names": order_product["category_names"][:5],
            },
            "delivery_analysis": delivery,
            "payment_reconciliation": {
                "currency": payment["currency"],
                "item_total_brl": payment["item_total_brl"],
                "freight_total_brl": payment["freight_total_brl"],
                "expected_total_brl": payment["expected_total_brl"],
                "payment_total_brl": payment["payment_total_brl"],
                "difference_brl": payment["difference_brl"],
                "reconciled": payment["reconciled"],
                "payment_types": payment["payment_types"],
            },
            "root_cause_analysis": policy["root_cause_analysis"],
            "evidence_ids": [],
            "financial_resolution": policy["financial_resolution"],
            "resolution_actions": policy["resolution_actions"],
        }

    def _write_metadata(self, logging_dir: Path, summary: dict[str, Any]) -> None:
        model_stats = self.model.stats() if self.model else None
        metadata = {
            "model": MODEL_NAME if self.model else "disabled_offline_verification",
            "model_parameter_size": MODEL_PARAMETER_SIZE if self.model else "0B",
            "model_provider": "groq" if self.model else None,
            "model_usage": model_stats,
            "framework": "python_stdlib_multi_agent_pipeline",
            "runtime": "local_python_venv",
            "policy_version": "EC_POLICY_V2",
            "processed_cases": summary["processed"],
            "cases_with_verification_errors": summary["errors"],
            "model_decision_statuses": summary["model_statuses"],
            "trace_file": "logging/trace.jsonl",
        }
        (logging_dir / "metadata.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

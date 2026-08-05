from __future__ import annotations

import re
from typing import Any

from .datastore import DataStore


TOP_LEVEL_FIELDS = [
    "case_id",
    "case_assessment",
    "affected_entities",
    "customer_context",
    "product_context",
    "delivery_analysis",
    "payment_reconciliation",
    "root_cause_analysis",
    "evidence_ids",
    "financial_resolution",
    "resolution_actions",
]

LIMITS = {
    ("affected_entities", "order_ids"): 5,
    ("affected_entities", "item_ids"): 5,
    ("affected_entities", "seller_ids"): 3,
    ("affected_entities", "payment_ids"): 5,
    ("customer_context", "related_order_ids"): 5,
    ("product_context", "product_ids"): 5,
    ("product_context", "category_names"): 5,
    ("root_cause_analysis", "ranked_causes"): 3,
    ("root_cause_analysis", "responsible_parties"): 3,
    ("evidence_ids",): 20,
    ("resolution_actions",): 5,
}

EVIDENCE_PATTERN = re.compile(
    r"^(order:[0-9a-f]+|item:[0-9a-f]+:\d+|payment:[0-9a-f]+:\d+|seller:[0-9a-f]+|policy:[A-Z_]+)$"
)


class VerifierAgent:
    name = "verifier_agent"

    def __init__(self, store: DataStore | None = None):
        self.store = store

    def run(self, output: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        for field in TOP_LEVEL_FIELDS:
            if field not in output:
                errors.append(f"missing top-level field: {field}")

        if errors:
            return errors

        confidence = output["case_assessment"].get("confidence")
        if not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
            errors.append("case_assessment.confidence must be in [0, 1]")

        status = output["case_assessment"].get("case_status")
        refund = output["financial_resolution"].get("recommended_refund_brl")
        if status not in {"action_required", "no_action"}:
            errors.append("case_assessment.case_status is invalid")
        if status == "action_required" and not (isinstance(refund, (int, float)) and refund > 0):
            errors.append("action_required must have positive refund")
        if status == "no_action" and refund != 0:
            errors.append("no_action must have zero refund")

        for path, limit in LIMITS.items():
            value = output
            for key in path:
                value = value[key]
            if len(value) > limit:
                errors.append(f"{'.'.join(path)} exceeds limit {limit}")

        for evidence_id in output["evidence_ids"]:
            if not EVIDENCE_PATTERN.match(evidence_id):
                errors.append(f"invalid evidence id: {evidence_id}")

        if self.store is not None:
            errors.extend(self._verify_source_ids(output))

        current_order_ids = set(output["affected_entities"]["order_ids"])
        related_order_ids = set(output["customer_context"]["related_order_ids"])
        if current_order_ids & related_order_ids:
            errors.append("related history order appears in affected_entities.order_ids")

        return errors

    def _verify_source_ids(self, output: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        assert self.store is not None

        for order_id in output["affected_entities"]["order_ids"]:
            if order_id not in self.store.orders_by_id:
                errors.append(f"unknown affected order id: {order_id}")
        for seller_id in output["affected_entities"]["seller_ids"]:
            if seller_id not in self.store.sellers_by_id:
                errors.append(f"unknown affected seller id: {seller_id}")
        for product_id in output["product_context"]["product_ids"]:
            if product_id not in self.store.products_by_id:
                errors.append(f"unknown product id: {product_id}")

        for item_id in output["affected_entities"]["item_ids"]:
            if not self._item_exists(item_id):
                errors.append(f"unknown affected item id: {item_id}")
        for payment_id in output["affected_entities"]["payment_ids"]:
            if not self._payment_exists(payment_id):
                errors.append(f"unknown affected payment id: {payment_id}")

        for evidence_id in output["evidence_ids"]:
            kind, value = evidence_id.split(":", 1)
            if kind == "order" and value not in self.store.orders_by_id:
                errors.append(f"unknown order evidence: {evidence_id}")
            elif kind == "item" and not self._item_exists(value):
                errors.append(f"unknown item evidence: {evidence_id}")
            elif kind == "payment" and not self._payment_exists(value):
                errors.append(f"unknown payment evidence: {evidence_id}")
            elif kind == "seller" and value not in self.store.sellers_by_id:
                errors.append(f"unknown seller evidence: {evidence_id}")

        return errors

    def _item_exists(self, compound_id: str) -> bool:
        order_id, separator, item_id = compound_id.partition(":")
        if not separator:
            return False
        return any(
            row.get("order_item_id") == item_id
            for row in self.store.items_by_order_id.get(order_id, [])
        )

    def _payment_exists(self, compound_id: str) -> bool:
        order_id, separator, sequence = compound_id.partition(":")
        if not separator:
            return False
        return any(
            row.get("payment_sequential") == sequence
            for row in self.store.payments_by_order_id.get(order_id, [])
        )

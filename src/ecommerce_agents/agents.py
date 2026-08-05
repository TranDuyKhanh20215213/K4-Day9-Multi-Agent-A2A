from __future__ import annotations

import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from .datastore import DataStore
from .utils import hours_between, round2, round_money, sort_numeric_string_rows, unique_preserve_order


class CoordinatorAgent:
    name = "coordinator_agent"

    def run(self, case: dict[str, Any]) -> dict[str, Any]:
        request = case.get("customer_request") or {}
        scope = case.get("investigation_scope") or {}
        return {
            "goal": "resolve_ecommerce_dispute_from_verified_olist_data",
            "claimed_order_id": request.get("claimed_order_id"),
            "policy_version": case.get("policy_version"),
            "requested_scope": {
                "customer_history": bool(scope.get("include_customer_history")),
                "product_context": bool(scope.get("include_product_context")),
            },
            "task_order": [
                "retrieve_order_bundle",
                "investigate_customer",
                "investigate_order_products",
                "reconcile_payments",
                "analyze_delivery",
                "apply_policy",
                "collect_evidence",
                "verify_output",
                "write_output",
            ],
            "reasoning_summary": (
                "The claimed order is the affected entity; domain agents must independently produce "
                "customer, item, payment, and delivery facts before policy resolution."
            ),
        }


class RetrievalAgent:
    name = "retrieval_agent"

    def run(self, order_id: str, store: DataStore) -> dict[str, Any]:
        return store.get_order_bundle(order_id)


class WriterAgent:
    name = "writer_agent"

    def run(self, output_path: Path, output: dict[str, Any]) -> None:
        output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class CustomerAgent:
    name = "customer_agent"

    def run(self, bundle: dict[str, Any], store: DataStore) -> dict[str, Any]:
        order = bundle["order"]
        customer = bundle["customer"]
        if not order or not customer:
            return {"customer_unique_id": None, "related_order_ids": []}

        current_order_id = order["order_id"]
        customer_unique_id = customer["customer_unique_id"]
        related = [
            row["order_id"]
            for row in store.orders_by_customer_unique_id.get(customer_unique_id, [])
            if row["order_id"] != current_order_id
        ]
        return {
            "customer_unique_id": customer_unique_id,
            "related_order_ids": related[:5],
        }


class OrderProductAgent:
    name = "order_product_agent"

    def run(self, bundle: dict[str, Any], store: DataStore) -> dict[str, Any]:
        items = sort_numeric_string_rows(bundle["items"], "order_item_id")
        item_ids = [f'{row["order_id"]}:{row["order_item_id"]}' for row in items]
        seller_ids = unique_preserve_order([row.get("seller_id") for row in items])
        product_ids = unique_preserve_order([row.get("product_id") for row in items])

        categories: list[str] = []
        for product_id in product_ids:
            product = store.products_by_id.get(product_id, {})
            source_category = product.get("product_category_name") or ""
            if source_category:
                translated_category = store.category_translation_by_name.get(source_category) or source_category
                categories.append(translated_category)

        category_names = unique_preserve_order(categories)
        return {
            "items": items,
            "item_ids": item_ids,
            "seller_ids": seller_ids,
            "product_ids": product_ids,
            "category_names": category_names,
            "flags": {
                "multi_item_order": len(items) >= 2,
                "multi_seller_order": len(seller_ids) >= 2,
                "multiple_categories": len(category_names) >= 2,
            },
        }


class PaymentAgent:
    name = "payment_agent"

    def run(self, bundle: dict[str, Any], order_product: dict[str, Any]) -> dict[str, Any]:
        items = order_product["items"]
        payments = sort_numeric_string_rows(bundle["payments"], "payment_sequential")

        item_total = sum((Decimal(row.get("price") or "0") for row in items), Decimal("0"))
        freight_total = sum((Decimal(row.get("freight_value") or "0") for row in items), Decimal("0"))
        payment_total = sum((Decimal(row.get("payment_value") or "0") for row in payments), Decimal("0"))

        if items:
            expected_total = item_total + freight_total
            difference = payment_total - expected_total
            reconciled = abs(difference) <= Decimal("0.10")
            expected_total_brl = round_money(expected_total)
            difference_brl = round_money(difference)
        else:
            expected_total_brl = None
            difference_brl = None
            reconciled = None

        payment_types = unique_preserve_order([row.get("payment_type") for row in payments])
        payment_ids = [f'{row["order_id"]}:{row["payment_sequential"]}' for row in payments]

        return {
            "payments": payments,
            "payment_ids": payment_ids,
            "currency": "BRL",
            "item_total_brl": round_money(item_total),
            "freight_total_brl": round_money(freight_total),
            "expected_total_brl": expected_total_brl,
            "payment_total_brl": round_money(payment_total),
            "difference_brl": difference_brl,
            "reconciled": reconciled,
            "payment_types": payment_types,
            "flags": {
                "split_payment": len(payments) >= 2,
            },
        }


class DeliveryAgent:
    name = "delivery_agent"

    def run(self, bundle: dict[str, Any], order_product: dict[str, Any]) -> dict[str, Any]:
        order = bundle["order"] or {}
        carrier_handoff_at = order.get("order_delivered_carrier_date") or None
        delivered_at = order.get("order_delivered_customer_date") or None
        estimated_at = order.get("order_estimated_delivery_date") or None

        limits_by_seller: dict[str, list[str]] = defaultdict(list)
        for item in order_product["items"]:
            seller_id = item.get("seller_id")
            shipping_limit = item.get("shipping_limit_date")
            if seller_id and shipping_limit:
                limits_by_seller[seller_id].append(shipping_limit)

        seller_handoff_analysis = []
        late_handoff_seller_ids = []
        for seller_id in order_product["seller_ids"]:
            limits = sorted(limits_by_seller.get(seller_id, []))
            shipping_limit_at = limits[0] if limits else None
            handoff_variance = hours_between(carrier_handoff_at, shipping_limit_at)
            late_handoff = handoff_variance is not None and handoff_variance > 0
            if late_handoff:
                late_handoff_seller_ids.append(seller_id)
            seller_handoff_analysis.append(
                {
                    "seller_id": seller_id,
                    "shipping_limit_at": shipping_limit_at,
                    "handoff_variance_hours": handoff_variance,
                    "late_handoff": late_handoff,
                }
            )

        return {
            "delivered_at": delivered_at,
            "estimated_delivery_at": estimated_at,
            "carrier_handoff_at": carrier_handoff_at,
            "delivery_variance_hours": hours_between(delivered_at, estimated_at),
            "seller_handoff_analysis": seller_handoff_analysis,
            "late_handoff_seller_ids": late_handoff_seller_ids,
        }


class EvidenceAgent:
    name = "evidence_agent"

    def run(
        self,
        bundle: dict[str, Any],
        order_product: dict[str, Any],
        payment: dict[str, Any],
        policy: dict[str, Any],
    ) -> list[str]:
        order_id = bundle["order_id"]
        evidence = [f"order:{order_id}"]
        evidence.extend(f"item:{item_id}" for item_id in order_product["item_ids"][:5])
        evidence.extend(f"payment:{payment_id}" for payment_id in payment["payment_ids"][:5])
        for party in policy["root_cause_analysis"]["responsible_parties"]:
            if party["party_type"] == "seller":
                evidence.append(f'seller:{party["party_id"]}')
        for cause in policy["root_cause_analysis"]["ranked_causes"][:3]:
            evidence.append(f'policy:{cause["cause_code"]}')
        return unique_preserve_order(evidence)[:20]


def secondary_issues(
    customer: dict[str, Any],
    order_product: dict[str, Any],
    payment: dict[str, Any],
) -> list[str]:
    issues: list[str] = []
    if order_product["flags"]["multi_item_order"]:
        issues.append("multi_item_order")
    if order_product["flags"]["multi_seller_order"]:
        issues.append("multi_seller_order")
    if payment["flags"]["split_payment"]:
        issues.append("split_payment")
    if customer["related_order_ids"]:
        issues.append("repeat_customer")
    if order_product["flags"]["multiple_categories"]:
        issues.append("multiple_categories")
    return issues

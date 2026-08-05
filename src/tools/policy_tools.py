"""Tool của Policy Agent — bảng điều kiện + bảng suy dẫn EC_POLICY_V2.

LLM chỉ được CHỌN NHÃN từ bảng điều kiện này; mọi con số (refund, confidence)
do tool gán vào sau. `decide_primary_deterministic` là fallback / đối chứng drift.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..config import CONFIDENCE_BY_ISSUE, LIMITS
from ..schema import SECONDARY_ISSUE_ORDER

# Thứ tự ưu tiên BẮT BUỘC — đọc bảng README §4 từ trên xuống.
# Bẫy đắt nhất của đề: late_* phải đứng TRƯỚC valid_split_payment.
PRIORITY_RULES = (
    "canceled_order_paid",
    "unavailable_order_paid",
    "late_delivery_seller",
    "late_delivery_logistics",
    "valid_split_payment",
    "unsupported_late_claim",
)

# primary_issue -> (party_type, party_id | None nếu lấy từ late_handoff_seller_ids)
RESPONSIBILITY = {
    "canceled_order_paid": ("platform", "OLIST_PLATFORM"),
    "unavailable_order_paid": ("platform", "OLIST_PLATFORM"),
    "late_delivery_seller": ("seller", None),
    "late_delivery_logistics": ("logistics_provider", "LOGISTICS_PROVIDER"),
    "valid_split_payment": (None, None),
    "unsupported_late_claim": (None, None),
}

RANKED_CAUSES = {
    "canceled_order_paid": ["ORDER_CANCELED_AFTER_PAYMENT"],
    "unavailable_order_paid": ["ORDER_UNAVAILABLE_AFTER_PAYMENT"],
    "late_delivery_seller": ["SELLER_HANDOFF_AFTER_LIMIT", "CARRIER_DELIVERED_AFTER_ESTIMATE"],
    "late_delivery_logistics": ["CARRIER_DELIVERED_AFTER_ESTIMATE"],
    "valid_split_payment": ["MULTIPLE_PAYMENTS_RECONCILED"],
    "unsupported_late_claim": ["DELIVERY_WITHIN_ESTIMATE"],
}

PRIMARY_ACTION = {
    "canceled_order_paid": "issue_full_refund",
    "unavailable_order_paid": "issue_full_refund",
    "late_delivery_seller": "refund_freight",
    "late_delivery_logistics": "refund_freight",
    "valid_split_payment": "explain_valid_split_payment",
    "unsupported_late_claim": "reject_late_refund",
}

REFUND_BASIS = {
    "canceled_order_paid": "payment_total_brl",
    "unavailable_order_paid": "payment_total_brl",
    "late_delivery_seller": "freight_total_brl",
    "late_delivery_logistics": "freight_total_brl",
    "valid_split_payment": "zero",
    "unsupported_late_claim": "zero",
}

TOOL_SPEC = {
    "type": "function",
    "function": {
        "name": "evaluate_conditions",
        "description": (
            "Tính sẵn bảng điều kiện boolean của EC_POLICY_V2 từ blackboard facts. "
            "Không quyết định nhãn, chỉ trả điều kiện."
        ),
        "parameters": {
            "type": "object",
            "properties": {"case_id": {"type": "string"}},
            "required": ["case_id"],
        },
    },
}


def _r2(x: Optional[float]) -> Optional[float]:
    if x is None:
        return None
    v = round(x + 0.0, 2)
    return 0.0 if v == 0 else v


def evaluate_conditions(facts: Dict[str, Any]) -> Dict[str, Any]:
    """facts = blackboard {customer, order, items, products, payment, delivery}."""
    order = facts["order"]
    items = facts["items"]
    products = facts["products"]
    payment = facts["payment"]
    delivery = facts["delivery"]
    customer = facts["customer"]

    status = order.get("order_status")
    payment_total = payment.get("payment_total_brl") or 0.0

    return {
        "order_status": status,
        "cond_canceled_paid": status == "canceled" and payment_total > 0,
        "cond_unavailable_paid": status == "unavailable" and payment_total > 0,
        "cond_delivered_late": bool(delivery.get("delivered_late")),
        "cond_any_late_handoff": bool(delivery.get("any_late_handoff")),
        "cond_multi_payment": payment.get("n_payment_rows", 0) >= 2,
        "cond_reconciled": payment.get("reconciled"),
        "n_items": items.get("n_items", 0),
        "n_distinct_sellers": items.get("n_distinct_sellers", 0),
        "n_payment_rows": payment.get("n_payment_rows", 0),
        "n_related_orders": len(customer.get("related_order_ids") or []),
        "n_distinct_categories": products.get("n_distinct_categories", 0),
        "payment_total_brl": payment.get("payment_total_brl"),
        "freight_total_brl": payment.get("freight_total_brl"),
        "late_handoff_seller_ids": delivery.get("late_handoff_seller_ids", []),
        "seller_ids_ordered": items.get("seller_ids_ordered", []),
    }


def decide_primary_deterministic(cond: Dict[str, Any]) -> str:
    """Áp thứ tự ưu tiên §3.6. Đây là chân lý đối chứng cho nhãn của LLM."""
    if cond["cond_canceled_paid"]:
        return "canceled_order_paid"
    if cond["cond_unavailable_paid"]:
        return "unavailable_order_paid"
    if cond["cond_delivered_late"] and cond["cond_any_late_handoff"]:
        return "late_delivery_seller"
    if cond["cond_delivered_late"] and not cond["cond_any_late_handoff"]:
        return "late_delivery_logistics"
    if cond["cond_multi_payment"] and cond["cond_reconciled"] is True:
        return "valid_split_payment"
    if not cond["cond_delivered_late"] and cond["cond_reconciled"] is True:
        return "unsupported_late_claim"
    # Không case nào trong bộ đề rơi vào đây; giữ nhánh an toàn nhất.
    return "unsupported_late_claim"


def decide_secondary_deterministic(cond: Dict[str, Any]) -> List[str]:
    """Append theo ĐÚNG thứ tự cố định, bỏ qua điều kiện không thoả."""
    flags = {
        "multi_item_order": cond["n_items"] >= 2,
        "multi_seller_order": cond["n_distinct_sellers"] >= 2,
        "split_payment": cond["n_payment_rows"] >= 2,
        "repeat_customer": cond["n_related_orders"] >= 1,
        "multiple_categories": cond["n_distinct_categories"] >= 2,
    }
    return [name for name in SECONDARY_ISSUE_ORDER if flags[name]]


def derive_decision(primary: str, cond: Dict[str, Any]) -> Dict[str, Any]:
    """Từ nhãn primary (do LLM chọn hoặc deterministic) suy ra toàn bộ phần còn lại.

    Mọi con số ở đây lấy nguyên vẹn từ tool, LLM không chạm vào.
    """
    # ---- refund ------------------------------------------------------
    basis = REFUND_BASIS[primary]
    if basis == "zero":
        refund = 0.0
    else:
        refund = _r2(cond.get(basis)) or 0.0
    refund = _r2(refund) or 0.0

    # ---- responsible parties ------------------------------------------
    party_type, party_id = RESPONSIBILITY[primary]
    parties: List[Dict[str, str]] = []
    responsible_seller_ids: List[str] = []
    if party_type == "seller":
        responsible_seller_ids = list(cond.get("late_handoff_seller_ids") or [])[
            : LIMITS["responsible_parties"]
        ]
        parties = [{"party_type": "seller", "party_id": sid} for sid in responsible_seller_ids]
    elif party_type is not None:
        parties = [{"party_type": party_type, "party_id": party_id}]
    parties = parties[: LIMITS["responsible_parties"]]

    # ---- ranked causes -------------------------------------------------
    causes = [
        {"cause_code": code, "rank": idx + 1}
        for idx, code in enumerate(RANKED_CAUSES[primary][: LIMITS["ranked_causes"]])
    ]

    # ---- resolution actions --------------------------------------------
    actions: List[str] = [PRIMARY_ACTION[primary]]
    if cond.get("late_handoff_seller_ids"):
        actions.append("review_seller_handoff")
    elif cond["cond_delivered_late"] and not cond["cond_any_late_handoff"]:
        actions.append("review_carrier_delay")
    if refund > 0:
        actions.append("verify_refund_completion")
    if cond["n_distinct_sellers"] >= 2:
        actions.append("coordinate_multi_seller_case")
    if cond["n_payment_rows"] >= 2 and primary != "valid_split_payment":
        actions.append("verify_payment_allocation")
    actions = list(dict.fromkeys(actions))[: LIMITS["resolution_actions"]]

    return {
        "primary_issue": primary,
        "secondary_issues": decide_secondary_deterministic(cond),
        "case_status": "action_required" if refund > 0 else "no_action",
        "confidence": CONFIDENCE_BY_ISSUE[primary],
        "recommended_refund_brl": refund,
        "ranked_causes": causes,
        "responsible_parties": parties,
        "responsible_seller_ids": responsible_seller_ids,
        "resolution_actions": actions,
        "cause_codes": [c["cause_code"] for c in causes],
    }

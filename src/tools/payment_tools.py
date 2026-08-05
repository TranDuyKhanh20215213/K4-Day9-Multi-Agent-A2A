"""Tool của Payment Agent — đối soát payment với item + freight.

Quy tắc:
  - sort payment theo payment_sequential tăng dần
  - payment_types unique GIỮ THỨ TỰ XUẤT HIỆN (không sort alphabet)
  - order KHÔNG có item row -> item/freight/expected/difference/reconciled = null,
    payment_total vẫn tính bình thường (6 case unavailable cần số này để hoàn tiền)
  - round(x, 2) ở BƯỚC CUỐI, không round trung gian
"""
from __future__ import annotations

from typing import Any, Dict

from ..config import LIMITS, RECONCILE_TOLERANCE_BRL
from ..data_store import get_store

TOOL_SPEC = {
    "type": "function",
    "function": {
        "name": "reconcile",
        "description": (
            "Đối soát tài chính của order: tổng item, tổng freight, tổng payment, "
            "chênh lệch và cờ reconciled theo ngưỡng 0.10 BRL."
        ),
        "parameters": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
        },
    },
}


def _r2(x: float) -> float:
    """round(x, 2) và triệt tiêu -0.0."""
    v = round(x + 0.0, 2)
    return 0.0 if v == 0 else v


def reconcile(order_id: str) -> Dict[str, Any]:
    st = get_store()
    items = st.items_by_order.get(order_id, [])
    payments = st.payments_by_order.get(order_id, [])

    payment_total = _r2(sum(p["_value"] for p in payments))
    payment_types = list(dict.fromkeys([p.get("payment_type") for p in payments if p.get("payment_type")]))
    payment_ids = [f"{order_id}:{p['_seq_int']}" for p in payments]

    if not items:
        # khối null bắt buộc (README §4)
        return {
            "order_id": order_id,
            "item_total_brl": None,
            "freight_total_brl": None,
            "expected_total_brl": None,
            "payment_total_brl": payment_total,
            "difference_brl": None,
            "reconciled": None,
            "payment_types": payment_types[: LIMITS["payment_types"]],
            "payment_ids": payment_ids,
            "n_payment_rows": len(payments),
            "has_items": False,
        }

    item_total_raw = sum(i["_price"] for i in items)
    freight_total_raw = sum(i["_freight"] for i in items)
    expected_raw = item_total_raw + freight_total_raw
    difference_raw = sum(p["_value"] for p in payments) - expected_raw

    item_total = _r2(item_total_raw)
    freight_total = _r2(freight_total_raw)
    expected_total = _r2(expected_raw)
    difference = _r2(payment_total - expected_total)  # nhất quán với các số đã xuất

    return {
        "order_id": order_id,
        "item_total_brl": item_total,
        "freight_total_brl": freight_total,
        "expected_total_brl": expected_total,
        "payment_total_brl": payment_total,
        "difference_brl": difference,
        "reconciled": abs(difference_raw) <= RECONCILE_TOLERANCE_BRL,
        "payment_types": payment_types[: LIMITS["payment_types"]],
        "payment_ids": payment_ids,
        "n_payment_rows": len(payments),
        "has_items": True,
    }

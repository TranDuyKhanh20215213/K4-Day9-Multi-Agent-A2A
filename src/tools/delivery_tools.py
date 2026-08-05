"""Tool của Delivery Agent — mọi phép trừ timestamp nằm ở đây.

Công thức (README §4):
  delivery_variance_hours = (delivered_customer - estimated_delivery) / 3600
  handoff_variance_hours  = (delivered_carrier  - shipping_limit SỚM NHẤT của seller) / 3600
  delivered_late = delivery_variance_hours > 0
  late_handoff   = handoff_variance_hours   > 0

Giữ DẤU ÂM khi giao sớm (không clamp về 0).
Timestamp xuất ra là chuỗi nguyên văn trong CSV, không parse-rồi-format lại.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from ..config import LIMITS, SELLER_HANDOFF_WHEN_ITEMS_EXIST, TS_FORMAT
from ..data_store import get_store

TOOL_SPEC = {
    "type": "function",
    "function": {
        "name": "analyze_delivery",
        "description": (
            "Tính delivery variance so với estimated date và handoff variance của từng "
            "seller so với shipping_limit_date. Trả về giờ (2 chữ số thập phân)."
        ),
        "parameters": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
        },
    },
}


def _parse(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        return datetime.strptime(ts, TS_FORMAT)
    except ValueError:
        return None


def _hours(a: Optional[datetime], b: Optional[datetime]) -> Optional[float]:
    if a is None or b is None:
        return None
    v = round((a - b).total_seconds() / 3600.0, 2)
    return 0.0 if v == 0 else v


def analyze_delivery(order_id: str) -> Dict[str, Any]:
    st = get_store()
    order = st.orders.get(order_id) or {}
    items = st.items_by_order.get(order_id, [])

    delivered_at = order.get("order_delivered_customer_date")
    estimated_at = order.get("order_estimated_delivery_date")
    carrier_at = order.get("order_delivered_carrier_date")

    delivery_variance = _hours(_parse(delivered_at), _parse(estimated_at))
    delivered_late = bool(delivery_variance is not None and delivery_variance > 0)

    handoff_rows: List[Dict[str, Any]] = []
    late_sellers: List[str] = []

    if items and SELLER_HANDOFF_WHEN_ITEMS_EXIST:
        # 1 dòng / seller, thứ tự = thứ tự seller xuất hiện theo order_item_id tăng dần
        earliest_limit: Dict[str, str] = {}
        for it in items:
            sid = it.get("seller_id")
            lim = it.get("shipping_limit_date")
            if not sid:
                continue
            if sid not in earliest_limit:
                earliest_limit[sid] = lim
            elif lim and earliest_limit[sid] and lim < earliest_limit[sid]:
                earliest_limit[sid] = lim  # so sánh chuỗi ISO == so sánh thời gian

        carrier_dt = _parse(carrier_at)
        for sid, lim in earliest_limit.items():
            var = _hours(carrier_dt, _parse(lim))
            late = bool(var is not None and var > 0)
            handoff_rows.append(
                {
                    "seller_id": sid,
                    "shipping_limit_at": lim,
                    "handoff_variance_hours": var,
                    "late_handoff": late,
                }
            )
            if late:
                late_sellers.append(sid)

    handoff_rows = handoff_rows[: LIMITS["seller_handoff_analysis"]]
    late_sellers = [s for s in late_sellers if s in {r["seller_id"] for r in handoff_rows}]
    late_sellers = late_sellers[: LIMITS["seller_ids"]]

    return {
        "order_id": order_id,
        "delivered_at": delivered_at,
        "estimated_delivery_at": estimated_at,
        "carrier_handoff_at": carrier_at,
        "delivery_variance_hours": delivery_variance,
        "seller_handoff_analysis": handoff_rows,
        "late_handoff_seller_ids": late_sellers,
        "delivered_late": delivered_late,
        "any_late_handoff": bool(late_sellers),
    }

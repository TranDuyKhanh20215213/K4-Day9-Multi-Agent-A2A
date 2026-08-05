"""Tool của Customer Agent."""
from __future__ import annotations

from typing import Any, Dict

from ..config import LIMITS
from ..data_store import get_store

TOOL_SPEC = {
    "type": "function",
    "function": {
        "name": "lookup_customer",
        "description": (
            "Tra cứu danh tính khách hàng của một order và các order khác cùng "
            "customer_unique_id (lịch sử mua hàng). Trả về dữ liệu thô từ CSV."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string", "description": "claimed_order_id của case"}
            },
            "required": ["order_id"],
        },
    },
}


def lookup_customer(order_id: str) -> Dict[str, Any]:
    """orders -> customers -> mọi order cùng customer_unique_id (loại chính nó)."""
    st = get_store()
    order = st.orders.get(order_id)
    if order is None:
        return {
            "order_id": order_id,
            "customer_id": None,
            "customer_unique_id": None,
            "related_order_ids": [],
            "order_count": 0,
            "repeat_customer": False,
        }

    customer_id = order.get("customer_id")
    customer = st.customers.get(customer_id or "")
    customer_unique_id = customer.get("customer_unique_id") if customer else None

    related = []
    if customer_unique_id:
        # đã sort sẵn theo order_purchase_timestamp tăng dần trong data_store
        related = [
            oid
            for oid in st.orders_by_unique_customer.get(customer_unique_id, [])
            if oid != order_id
        ]

    limited = related[: LIMITS["related_order_ids"]]
    return {
        "order_id": order_id,
        "customer_id": customer_id,
        "customer_unique_id": customer_unique_id,
        "related_order_ids": limited,
        "order_count": len(related) + 1,
        # repeat_customer xét trên TOÀN BỘ lịch sử, không phải sau khi cắt 5
        "repeat_customer": len(related) >= 1,
    }

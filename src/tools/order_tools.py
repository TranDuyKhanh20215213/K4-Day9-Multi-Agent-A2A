"""Tools của Order & Product Agent.

BẪY §0.4: 21/50 case có product_id trùng giữa các item row.
=> mọi list id/category đều dedupe GIỮ THỨ TỰ XUẤT HIỆN bằng dict.fromkeys,
   sau khi đã sort item theo order_item_id tăng dần.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..data_store import get_store

TOOL_SPECS = [
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "Lấy bản ghi order thô: status và 4 mốc timestamp.",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_items",
            "description": (
                "Lấy toàn bộ order_items của order, sort theo order_item_id tăng dần, "
                "kèm danh sách seller_id/product_id unique giữ thứ tự."
            ),
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_products",
            "description": "Lấy category name của danh sách product_id (giữ thứ tự đầu vào).",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_ids": {"type": "array", "items": {"type": "string"}}
                },
                "required": ["product_ids"],
            },
        },
    },
]


def _dedupe(seq: List[Optional[str]]) -> List[str]:
    """Unique giữ thứ tự xuất hiện, bỏ None."""
    return list(dict.fromkeys([s for s in seq if s]))


def get_order(order_id: str) -> Dict[str, Any]:
    st = get_store()
    o = st.orders.get(order_id)
    if o is None:
        return {"order_id": order_id, "found": False, "order_status": None}
    return {
        "order_id": order_id,
        "found": True,
        "customer_id": o.get("customer_id"),
        "order_status": o.get("order_status"),
        "order_purchase_timestamp": o.get("order_purchase_timestamp"),
        "order_approved_at": o.get("order_approved_at"),
        "order_delivered_carrier_date": o.get("order_delivered_carrier_date"),
        "order_delivered_customer_date": o.get("order_delivered_customer_date"),
        "order_estimated_delivery_date": o.get("order_estimated_delivery_date"),
    }


def get_items(order_id: str) -> Dict[str, Any]:
    st = get_store()
    rows = st.items_by_order.get(order_id, [])
    items = [
        {
            "order_item_id": r["_order_item_id_int"],
            "product_id": r.get("product_id"),
            "seller_id": r.get("seller_id"),
            "shipping_limit_date": r.get("shipping_limit_date"),
            "price": r["_price"],
            "freight_value": r["_freight"],
        }
        for r in rows
    ]
    seller_ids = _dedupe([i["seller_id"] for i in items])
    product_ids = _dedupe([i["product_id"] for i in items])
    return {
        "order_id": order_id,
        "items": items,
        "n_items": len(items),
        "seller_ids_ordered": seller_ids,
        "product_ids_ordered": product_ids,
        "n_distinct_sellers": len(seller_ids),
        "item_ids": [f"{order_id}:{i['order_item_id']}" for i in items],
    }


def get_products(product_ids: List[str]) -> Dict[str, Any]:
    """Giữ thứ tự product_ids đầu vào; category dedupe giữ thứ tự."""
    st = get_store()
    per_product = [
        {"product_id": pid, "category_name": st.category_of(pid)} for pid in product_ids
    ]
    categories = _dedupe([p["category_name"] for p in per_product])
    return {
        "products": per_product,
        "category_names_ordered": categories,
        "n_distinct_categories": len(categories),
    }

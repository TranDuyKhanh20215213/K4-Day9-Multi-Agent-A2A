"""Tool core deterministic — LLM không bao giờ tự tính con số nào ở đây.

Mỗi tool nhận `order_id` (hoặc list id) và trả về dict thuần JSON-serializable.
Registry `TOOL_REGISTRY` dùng cho vòng tool-calling của Ollama.
"""
from __future__ import annotations

from .customer_tools import lookup_customer
from .delivery_tools import analyze_delivery
from .order_tools import get_items, get_order, get_products
from .payment_tools import reconcile
from .policy_tools import evaluate_conditions

TOOL_REGISTRY = {
    "lookup_customer": lookup_customer,
    "get_order": get_order,
    "get_items": get_items,
    "get_products": get_products,
    "reconcile": reconcile,
    "analyze_delivery": analyze_delivery,
    "evaluate_conditions": evaluate_conditions,
}

__all__ = [
    "TOOL_REGISTRY",
    "lookup_customer",
    "get_order",
    "get_items",
    "get_products",
    "reconcile",
    "analyze_delivery",
    "evaluate_conditions",
]

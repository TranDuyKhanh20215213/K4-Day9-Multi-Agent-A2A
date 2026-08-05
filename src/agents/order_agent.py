"""Order & Product Agent — order status, item, seller, product, category."""
from __future__ import annotations

from typing import Any, Dict

from ..tools.order_tools import TOOL_SPECS, get_items, get_order, get_products
from .base import BaseAgent

SYSTEM = (
    "Bạn là Order & Product Agent. Nhiệm vụ: lấy trạng thái order, toàn bộ item row, "
    "danh sách seller, product và category. Luôn gọi tool, không tự suy đoán dữ liệu. "
    "Thứ tự mảng phải bám theo order_item_id tăng dần."
)


class OrderProductAgent(BaseAgent):
    name = "order_agent"
    uses_llm = True

    def run(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        order_id = payload["order_id"]
        include_product = payload.get("include_product_context", True)

        self.ask_llm_tool_choice(
            system=SYSTEM,
            user=(
                f"Điều tra order_id={order_id}. "
                f"include_product_context={include_product}. "
                "Chọn các tool cần gọi để dựng bối cảnh order/item/product."
            ),
            tools=TOOL_SPECS,
            default=["get_order", "get_items", "get_products"],
        )

        order = self.call_tool(get_order, order_id)
        items = self.call_tool(get_items, order_id)

        if include_product:
            products = self.call_tool(get_products, items["product_ids_ordered"])
        else:
            products = {
                "products": [],
                "category_names_ordered": [],
                "n_distinct_categories": 0,
            }

        return {
            "order": order,
            "items": items,
            "products": products,
            "scope_product": include_product,
        }

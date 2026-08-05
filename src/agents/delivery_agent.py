"""Delivery Agent — delivery variance và seller handoff variance."""
from __future__ import annotations

from typing import Any, Dict

from ..tools.delivery_tools import TOOL_SPEC, analyze_delivery
from .base import BaseAgent

SYSTEM = (
    "Bạn là Delivery Agent. Nhiệm vụ: đo độ trễ giao hàng so với estimated date và "
    "độ trễ bàn giao carrier của từng seller so với shipping_limit_date. "
    "Không tự tính hiệu thời gian — gọi tool analyze_delivery và dùng nguyên kết quả."
)


class DeliveryAgent(BaseAgent):
    name = "delivery_agent"
    uses_llm = True

    def run(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        order_id = payload["order_id"]

        chosen = self.ask_llm_tool_choice(
            system=SYSTEM,
            user=f"Phân tích tiến trình giao hàng của order_id={order_id}.",
            tools=[TOOL_SPEC],
            default=["analyze_delivery"],
        )
        if "analyze_delivery" not in chosen:
            self._fallbacks.append("delivery:tool_not_selected")

        facts = self.call_tool(analyze_delivery, order_id)
        facts["llm_tool_choice"] = chosen
        return facts

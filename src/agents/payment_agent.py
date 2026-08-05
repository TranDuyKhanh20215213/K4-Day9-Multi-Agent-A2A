"""Payment Agent — đối soát payment với item + freight."""
from __future__ import annotations

from typing import Any, Dict

from ..tools.payment_tools import TOOL_SPEC, reconcile
from .base import BaseAgent

SYSTEM = (
    "Bạn là Payment Agent. Nhiệm vụ: đối soát tổng payment với tổng item + freight. "
    "TUYỆT ĐỐI không tự cộng trừ hay làm tròn số tiền — mọi con số phải đến từ tool "
    "reconcile và được dùng nguyên vẹn."
)


class PaymentAgent(BaseAgent):
    name = "payment_agent"
    uses_llm = True

    def run(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        order_id = payload["order_id"]

        chosen = self.ask_llm_tool_choice(
            system=SYSTEM,
            user=f"Đối soát tài chính cho order_id={order_id}.",
            tools=[TOOL_SPEC],
            default=["reconcile"],
        )
        if "reconcile" not in chosen:
            self._fallbacks.append("payment:tool_not_selected")

        facts = self.call_tool(reconcile, order_id)
        facts["llm_tool_choice"] = chosen
        return facts

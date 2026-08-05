"""Customer Agent — danh tính khách hàng + lịch sử order.

LLM: xác nhận investigation_scope, chọn tool, kết luận nhãn repeat_customer.
Tool: lookup_customer (mọi id/thứ tự đều từ đây).
"""
from __future__ import annotations

from typing import Any, Dict

from ..tools.customer_tools import TOOL_SPEC, lookup_customer
from .base import BaseAgent

SYSTEM = (
    "Bạn là Customer Agent trong hệ multi-agent xử lý khiếu nại thương mại điện tử. "
    "Nhiệm vụ: xác định danh tính khách hàng và lịch sử order. "
    "Bạn KHÔNG được tự bịa id hay tự tính toán — luôn gọi tool để lấy dữ liệu thật."
)


class CustomerAgent(BaseAgent):
    name = "customer_agent"
    uses_llm = True

    def run(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        order_id = payload["order_id"]
        include_history = payload.get("include_customer_history", True)

        if not include_history:
            # scope tắt lịch sử: vẫn cần customer_unique_id cho customer_context
            facts = self.call_tool(lookup_customer, order_id)
            facts["related_order_ids"] = []
            facts["repeat_customer"] = False
            facts["scope_history"] = False
            return facts

        chosen = self.ask_llm_tool_choice(
            system=SYSTEM,
            user=(
                f"Case cần điều tra order_id={order_id}. "
                f"investigation_scope.include_customer_history={include_history}. "
                "Hãy gọi tool phù hợp để lấy customer identity và các order lịch sử."
            ),
            tools=[TOOL_SPEC],
            default=["lookup_customer"],
        )

        facts: Dict[str, Any] = {}
        if "lookup_customer" in chosen:
            facts = self.call_tool(lookup_customer, order_id)
        else:  # LLM chọn sai/không chọn -> vẫn phải có dữ liệu
            self._fallbacks.append("customer:tool_not_selected")
            facts = self.call_tool(lookup_customer, order_id)

        facts["scope_history"] = True
        facts["llm_tool_choice"] = chosen
        return facts

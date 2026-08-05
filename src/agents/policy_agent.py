"""Policy Agent — agent DUY NHẤT mà LLM thật sự ra quyết định.

Input: bảng điều kiện boolean đã tính sẵn (không phải dữ liệu thô).
LLM output: chỉ 2 NHÃN — primary_issue và secondary_issues.
Mọi con số (refund, confidence) do `derive_decision` gán vào sau.

Lưới an toàn: nhãn của LLM luôn được đối chứng với engine deterministic.
Lệch => dùng deterministic và ghi `drift` vào trace (Plan A §6, P5).
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

from .. import config
from ..schema import PRIMARY_ISSUES, SECONDARY_ISSUE_ORDER
from ..tools.policy_tools import (
    decide_primary_deterministic,
    decide_secondary_deterministic,
    derive_decision,
    evaluate_conditions,
)
from .base import BaseAgent

SYSTEM = """Bạn là Policy Agent áp dụng chính sách EC_POLICY_V2 cho khiếu nại thương mại điện tử.

Bạn CHỈ được chọn NHÃN. Không được tính toán, không được bịa số tiền, không giải thích dài.

Chọn primary_issue theo THỨ TỰ ƯU TIÊN, dừng ở điều kiện đầu tiên thoả:
1. canceled_order_paid     : order_status = canceled    VÀ payment_total_brl > 0
2. unavailable_order_paid  : order_status = unavailable VÀ payment_total_brl > 0
3. late_delivery_seller    : cond_delivered_late = true VÀ cond_any_late_handoff = true
4. late_delivery_logistics : cond_delivered_late = true VÀ cond_any_late_handoff = false
5. valid_split_payment     : cond_multi_payment = true  VÀ cond_reconciled = true
6. unsupported_late_claim  : cond_delivered_late = false VÀ cond_reconciled = true

QUAN TRỌNG: nhánh late (3,4) LUÔN đứng trước valid_split_payment (5).
Một case vừa giao trễ vừa có nhiều payment row thì primary_issue là nhánh late, không phải split payment.

secondary_issues phải liệt kê theo ĐÚNG thứ tự cố định dưới đây, bỏ qua mục không thoả:
  multi_item_order      <- n_items >= 2
  multi_seller_order    <- n_distinct_sellers >= 2
  split_payment         <- n_payment_rows >= 2
  repeat_customer       <- n_related_orders >= 1
  multiple_categories   <- n_distinct_categories >= 2
"""

SCHEMA_HINT = (
    '{"primary_issue": "<một trong 6 nhãn>", '
    '"secondary_issues": ["<nhãn theo thứ tự chuẩn>"]}'
)


def _sanitize_secondary(raw: Any) -> List[str]:
    """Lọc nhãn hợp lệ, ép về đúng thứ tự chuẩn, khử trùng lặp."""
    if not isinstance(raw, list):
        return []
    picked = {s for s in raw if isinstance(s, str) and s in SECONDARY_ISSUE_ORDER}
    return [s for s in SECONDARY_ISSUE_ORDER if s in picked]


class PolicyAgent(BaseAgent):
    name = "policy_agent"
    uses_llm = True

    def run(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        facts = payload["facts"]
        repair = payload.get("repair_request")

        cond = self.call_tool(evaluate_conditions, facts)

        # ---- chân lý deterministic (baseline) --------------------------
        base_primary = decide_primary_deterministic(cond)
        base_secondary = decide_secondary_deterministic(cond)

        # ---- vòng LLM --------------------------------------------------
        llm_view = {
            k: cond[k]
            for k in (
                "order_status",
                "cond_canceled_paid",
                "cond_unavailable_paid",
                "cond_delivered_late",
                "cond_any_late_handoff",
                "cond_multi_payment",
                "cond_reconciled",
                "n_items",
                "n_distinct_sellers",
                "n_payment_rows",
                "n_related_orders",
                "n_distinct_categories",
            )
        }
        user = "Bảng điều kiện của case:\n" + json.dumps(llm_view, ensure_ascii=False, indent=2)
        if repair:
            user += (
                "\n\nVerifier đã từ chối kết luận trước đó. Lý do:\n"
                + json.dumps(repair, ensure_ascii=False)
                + "\nHãy chọn lại nhãn cho đúng thứ tự ưu tiên."
            )

        answer = self.ask_llm_json(
            system=SYSTEM,
            user=user,
            schema_hint=SCHEMA_HINT,
            default={"primary_issue": base_primary, "secondary_issues": base_secondary},
            tag="policy",
        )

        llm_primary = answer.get("primary_issue")
        llm_secondary = _sanitize_secondary(answer.get("secondary_issues"))

        # ---- đối chứng drift -------------------------------------------
        drift: List[str] = []
        if llm_primary not in PRIMARY_ISSUES:
            drift.append(f"primary_invalid:{llm_primary}")
            llm_primary = base_primary
        elif llm_primary != base_primary:
            drift.append(f"primary:{llm_primary}!={base_primary}")
        if llm_secondary != base_secondary:
            drift.append(f"secondary:{llm_secondary}!={base_secondary}")

        if drift and config.STRICT_LLM:
            raise RuntimeError(f"LLM drift under STRICT_LLM: {drift}")

        # Lưới an toàn: luôn nộp kết quả deterministic khi có lệch.
        primary = base_primary
        decision = derive_decision(primary, cond)
        decision["conditions"] = cond
        decision["llm_primary_issue"] = llm_primary
        decision["llm_secondary_issues"] = llm_secondary
        decision["baseline_primary_issue"] = base_primary
        decision["drift"] = drift
        decision["repair_round"] = payload.get("repair_round", 0)
        return decision

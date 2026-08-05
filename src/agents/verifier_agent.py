"""Verifier Agent — 12 gate deterministic + 1 lượt LLM critique.

Trả về:
  {"ok": bool, "violations": [...], "repairable": bool, "output": <đã auto-fix cơ học>}
Coordinator dựa vào `repairable` để phát repair_request về Policy Agent (tối đa 2 vòng).
"""
from __future__ import annotations

import json
import math
import re
from typing import Any, Dict, List, Optional

from ..config import LIMITS
from ..data_store import get_store
from ..schema import (
    PRIMARY_ISSUES,
    RESOLUTION_ACTIONS,
    ROOT_CAUSE_CODES,
    SECONDARY_ISSUE_ORDER,
    TS_REGEX,
    validate_output,
)
from .base import BaseAgent

TS_RE = re.compile(TS_REGEX)
EVIDENCE_RE = re.compile(
    r"^(order:[0-9a-f]{32}"
    r"|item:[0-9a-f]{32}:\d+"
    r"|payment:[0-9a-f]{32}:\d+"
    r"|seller:[0-9a-f]{32}"
    r"|policy:[A-Z_]+)$"
)

TOP_LEVEL_KEYS = (
    "case_id",
    "case_assessment",
    "affected_entities",
    "customer_context",
    "product_context",
    "delivery_analysis",
    "payment_reconciliation",
    "root_cause_analysis",
    "evidence_ids",
    "financial_resolution",
    "resolution_actions",
)

# Nhóm nhãn mà chỉ Policy Agent mới sửa được -> cần repair_request
POLICY_OWNED = ("gate03", "gate04", "gate05")

SYSTEM = (
    "Bạn là Verifier Agent. Bạn nhận một kết luận case đã qua 12 gate kiểm tra tự động. "
    "Chỉ trả lời JSON {\"approve\": true|false, \"note\": \"...\"}. "
    "Chỉ đặt approve=false khi thấy mâu thuẫn logic rõ ràng giữa primary_issue và "
    "bảng điều kiện. Không bình luận về định dạng số."
)


def _is_num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _bad_float(x: Any) -> bool:
    return _is_num(x) and (math.isnan(x) or math.isinf(x))


def _round2_ok(x: Any) -> bool:
    return not _is_num(x) or abs(round(float(x), 2) - float(x)) < 1e-9


class VerifierAgent(BaseAgent):
    name = "verifier_agent"
    uses_llm = True

    # ------------------------------------------------------------------
    def run(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        out: Dict[str, Any] = json.loads(json.dumps(payload["output"]))  # deep copy
        facts: Dict[str, Any] = payload["facts"]
        case_id: str = payload["case_id"]

        violations: List[str] = []
        out = self._auto_repair(out)

        self._gate_01_schema(out, violations)
        self._gate_02_case_id(out, case_id, violations)
        self._gate_03_primary(out, violations)
        self._gate_04_secondary_order(out, violations)
        self._gate_05_status(out, violations)
        self._gate_06_confidence(out, violations)
        self._gate_07_numbers(out, violations)
        self._gate_08_arithmetic(out, violations)
        self._gate_09_null_block(out, violations)
        self._gate_10_evidence(out, facts, violations)
        self._gate_11_limits(out, violations)
        self._gate_12_timestamps(out, violations)

        # pydantic là gate cuối, bao trùm mọi kiểu dữ liệu
        try:
            validate_output(out)
        except Exception as exc:  # noqa: BLE001
            violations.append(f"pydantic:{str(exc)[:300]}")

        llm_note = self._llm_critique(out, facts, violations)

        repairable = any(v.split(":")[0] in POLICY_OWNED for v in violations)
        return {
            "ok": not violations,
            "violations": violations,
            "repairable": repairable,
            "output": out,
            "llm_critique": llm_note,
        }

    # ------------------------------------------------------------------ repair
    def _auto_repair(self, out: Dict[str, Any]) -> Dict[str, Any]:
        """Sửa các lỗi cơ học (cắt mảng, làm tròn) — không đụng tới nhãn.

        §0.3: không case nào chạm trần nên nhánh cắt này thực tế không kích hoạt;
        giữ lại để an toàn và KHÔNG làm đổi thứ tự phần tử còn lại.
        """
        ae = out.get("affected_entities", {})
        for key in ("order_ids", "item_ids", "seller_ids", "payment_ids"):
            if isinstance(ae.get(key), list):
                ae[key] = ae[key][: LIMITS[key]]

        cc = out.get("customer_context", {})
        if isinstance(cc.get("related_order_ids"), list):
            cc["related_order_ids"] = cc["related_order_ids"][: LIMITS["related_order_ids"]]

        pc = out.get("product_context", {})
        for key in ("product_ids", "category_names"):
            if isinstance(pc.get(key), list):
                pc[key] = pc[key][: LIMITS[key]]

        da = out.get("delivery_analysis", {})
        if isinstance(da.get("seller_handoff_analysis"), list):
            da["seller_handoff_analysis"] = da["seller_handoff_analysis"][
                : LIMITS["seller_handoff_analysis"]
            ]
        if isinstance(da.get("late_handoff_seller_ids"), list):
            da["late_handoff_seller_ids"] = da["late_handoff_seller_ids"][: LIMITS["seller_ids"]]

        rca = out.get("root_cause_analysis", {})
        if isinstance(rca.get("ranked_causes"), list):
            rca["ranked_causes"] = rca["ranked_causes"][: LIMITS["ranked_causes"]]
        if isinstance(rca.get("responsible_parties"), list):
            rca["responsible_parties"] = rca["responsible_parties"][: LIMITS["responsible_parties"]]

        if isinstance(out.get("evidence_ids"), list):
            out["evidence_ids"] = out["evidence_ids"][: LIMITS["evidence_ids"]]
        if isinstance(out.get("resolution_actions"), list):
            out["resolution_actions"] = out["resolution_actions"][: LIMITS["resolution_actions"]]

        pr = out.get("payment_reconciliation", {})
        if isinstance(pr.get("payment_types"), list):
            pr["payment_types"] = pr["payment_types"][: LIMITS["payment_types"]]

        # làm tròn phòng hờ
        for holder, keys in (
            (pr, ("item_total_brl", "freight_total_brl", "expected_total_brl",
                  "payment_total_brl", "difference_brl")),
            (da, ("delivery_variance_hours",)),
            (out.get("financial_resolution", {}), ("recommended_refund_brl",)),
        ):
            for k in keys:
                if _is_num(holder.get(k)):
                    v = round(float(holder[k]), 2)
                    holder[k] = 0.0 if v == 0 else v
        for row in da.get("seller_handoff_analysis", []) or []:
            if _is_num(row.get("handoff_variance_hours")):
                v = round(float(row["handoff_variance_hours"]), 2)
                row["handoff_variance_hours"] = 0.0 if v == 0 else v
        return out

    # ------------------------------------------------------------------ gates
    def _gate_01_schema(self, out, v) -> None:
        for k in TOP_LEVEL_KEYS:
            if k not in out:
                v.append(f"gate01:missing_key:{k}")
        for extra in set(out) - set(TOP_LEVEL_KEYS):
            v.append(f"gate01:unexpected_key:{extra}")

    def _gate_02_case_id(self, out, case_id, v) -> None:
        if out.get("case_id") != case_id:
            v.append(f"gate02:case_id_mismatch:{out.get('case_id')}!={case_id}")

    def _gate_03_primary(self, out, v) -> None:
        p = out.get("case_assessment", {}).get("primary_issue")
        if p not in PRIMARY_ISSUES:
            v.append(f"gate03:invalid_primary:{p}")

    def _gate_04_secondary_order(self, out, v) -> None:
        sec = out.get("case_assessment", {}).get("secondary_issues", [])
        if not isinstance(sec, list):
            v.append("gate04:secondary_not_list")
            return
        if len(set(sec)) != len(sec):
            v.append("gate04:secondary_duplicate")
        idx = -1
        for s in sec:
            if s not in SECONDARY_ISSUE_ORDER:
                v.append(f"gate04:invalid_secondary:{s}")
                return
            j = SECONDARY_ISSUE_ORDER.index(s)
            if j <= idx:
                v.append(f"gate04:secondary_out_of_order:{sec}")
                return
            idx = j

    def _gate_05_status(self, out, v) -> None:
        refund = out.get("financial_resolution", {}).get("recommended_refund_brl", 0.0)
        status = out.get("case_assessment", {}).get("case_status")
        expected = "action_required" if _is_num(refund) and refund > 0 else "no_action"
        if status != expected:
            v.append(f"gate05:status_mismatch:{status}!={expected}")
        actions = out.get("resolution_actions", [])
        for a in actions:
            if a not in RESOLUTION_ACTIONS:
                v.append(f"gate05:invalid_action:{a}")

    def _gate_06_confidence(self, out, v) -> None:
        c = out.get("case_assessment", {}).get("confidence")
        if not _is_num(c) or not (0.0 <= float(c) <= 1.0):
            v.append(f"gate06:confidence_out_of_range:{c}")

    def _gate_07_numbers(self, out, v) -> None:
        pr = out.get("payment_reconciliation", {})
        da = out.get("delivery_analysis", {})
        checks = [
            *[(f"payment_reconciliation.{k}", pr.get(k)) for k in
              ("item_total_brl", "freight_total_brl", "expected_total_brl",
               "payment_total_brl", "difference_brl")],
            ("delivery_analysis.delivery_variance_hours", da.get("delivery_variance_hours")),
            ("financial_resolution.recommended_refund_brl",
             out.get("financial_resolution", {}).get("recommended_refund_brl")),
        ]
        for row in da.get("seller_handoff_analysis", []) or []:
            checks.append(("seller_handoff.handoff_variance_hours",
                           row.get("handoff_variance_hours")))
        for label, val in checks:
            if _bad_float(val):
                v.append(f"gate07:nan_or_inf:{label}")
            elif not _round2_ok(val):
                v.append(f"gate07:not_round2:{label}:{val}")

    def _gate_08_arithmetic(self, out, v) -> None:
        pr = out.get("payment_reconciliation", {})
        it, fr = pr.get("item_total_brl"), pr.get("freight_total_brl")
        exp, pay, diff = (pr.get("expected_total_brl"), pr.get("payment_total_brl"),
                          pr.get("difference_brl"))
        if it is None:
            return  # order không có item -> gate 09 lo
        if not all(_is_num(x) for x in (it, fr, exp, pay, diff)):
            v.append("gate08:non_numeric_money_block")
            return
        if abs((it + fr) - exp) > 0.011:
            v.append(f"gate08:expected_mismatch:{it}+{fr}!={exp}")
        if abs((pay - exp) - diff) > 0.011:
            v.append(f"gate08:difference_mismatch:{pay}-{exp}!={diff}")
        rec = pr.get("reconciled")
        if rec is not None and rec != (abs(diff) <= 0.10):
            v.append(f"gate08:reconciled_flag_mismatch:{rec}")

    def _gate_09_null_block(self, out, v) -> None:
        pr = out.get("payment_reconciliation", {})
        if pr.get("item_total_brl") is not None:
            return
        for k in ("freight_total_brl", "expected_total_brl", "difference_brl", "reconciled"):
            if pr.get(k) is not None:
                v.append(f"gate09:should_be_null:{k}")
        ae = out.get("affected_entities", {})
        pc = out.get("product_context", {})
        da = out.get("delivery_analysis", {})
        empties = {
            "item_ids": ae.get("item_ids"),
            "seller_ids": ae.get("seller_ids"),
            "product_ids": pc.get("product_ids"),
            "category_names": pc.get("category_names"),
            "seller_handoff_analysis": da.get("seller_handoff_analysis"),
            "late_handoff_seller_ids": da.get("late_handoff_seller_ids"),
        }
        for k, arr in empties.items():
            if arr:
                v.append(f"gate09:should_be_empty:{k}")

    def _gate_10_evidence(self, out, facts, v) -> None:
        st = get_store()
        order_id = facts["order"]["order_id"]
        valid_items = {str(i["order_item_id"]) for i in facts["items"]["items"]}
        valid_pays = {pid.split(":")[-1] for pid in facts["payment"]["payment_ids"]}
        seen = set()
        for ev in out.get("evidence_ids", []):
            if not isinstance(ev, str) or not EVIDENCE_RE.match(ev):
                v.append(f"gate10:bad_format:{ev}")
                continue
            if ev in seen:
                v.append(f"gate10:duplicate:{ev}")
            seen.add(ev)
            kind, _, rest = ev.partition(":")
            if kind == "order" and not st.has_order(rest):
                v.append(f"gate10:order_not_found:{ev}")
            elif kind == "item":
                oid, _, iid = rest.partition(":")
                if oid != order_id or iid not in valid_items:
                    v.append(f"gate10:item_not_found:{ev}")
            elif kind == "payment":
                oid, _, seq = rest.partition(":")
                if oid != order_id or seq not in valid_pays:
                    v.append(f"gate10:payment_not_found:{ev}")
            elif kind == "seller" and not st.has_seller(rest):
                v.append(f"gate10:seller_not_found:{ev}")
            elif kind == "policy" and rest not in ROOT_CAUSE_CODES:
                v.append(f"gate10:unknown_cause_code:{ev}")

    def _gate_11_limits(self, out, v) -> None:
        ae = out.get("affected_entities", {})
        cc = out.get("customer_context", {})
        pc = out.get("product_context", {})
        da = out.get("delivery_analysis", {})
        rca = out.get("root_cause_analysis", {})
        pairs = [
            ("order_ids", ae.get("order_ids", []), LIMITS["order_ids"]),
            ("item_ids", ae.get("item_ids", []), LIMITS["item_ids"]),
            ("seller_ids", ae.get("seller_ids", []), LIMITS["seller_ids"]),
            ("payment_ids", ae.get("payment_ids", []), LIMITS["payment_ids"]),
            ("related_order_ids", cc.get("related_order_ids", []), LIMITS["related_order_ids"]),
            ("product_ids", pc.get("product_ids", []), LIMITS["product_ids"]),
            ("category_names", pc.get("category_names", []), LIMITS["category_names"]),
            ("late_handoff_seller_ids", da.get("late_handoff_seller_ids", []), LIMITS["seller_ids"]),
            ("ranked_causes", rca.get("ranked_causes", []), LIMITS["ranked_causes"]),
            ("responsible_parties", rca.get("responsible_parties", []),
             LIMITS["responsible_parties"]),
            ("evidence_ids", out.get("evidence_ids", []), LIMITS["evidence_ids"]),
            ("resolution_actions", out.get("resolution_actions", []),
             LIMITS["resolution_actions"]),
        ]
        for name, arr, cap in pairs:
            if isinstance(arr, list) and len(arr) > cap:
                v.append(f"gate11:limit_exceeded:{name}:{len(arr)}>{cap}")

    def _gate_12_timestamps(self, out, v) -> None:
        da = out.get("delivery_analysis", {})
        fields = [
            ("delivered_at", da.get("delivered_at")),
            ("estimated_delivery_at", da.get("estimated_delivery_at")),
            ("carrier_handoff_at", da.get("carrier_handoff_at")),
        ]
        for row in da.get("seller_handoff_analysis", []) or []:
            fields.append(("shipping_limit_at", row.get("shipping_limit_at")))
        for name, val in fields:
            if val is None:
                continue
            if not isinstance(val, str) or not TS_RE.match(val):
                v.append(f"gate12:bad_timestamp:{name}:{val}")

    # ------------------------------------------------------------------ llm
    def _llm_critique(self, out, facts, violations) -> Optional[Dict[str, Any]]:
        summary = {
            "primary_issue": out.get("case_assessment", {}).get("primary_issue"),
            "secondary_issues": out.get("case_assessment", {}).get("secondary_issues"),
            "case_status": out.get("case_assessment", {}).get("case_status"),
            "recommended_refund_brl": out.get("financial_resolution", {}).get(
                "recommended_refund_brl"
            ),
            "order_status": facts["order"].get("order_status"),
            "delivered_late": facts["delivery"].get("delivered_late"),
            "any_late_handoff": facts["delivery"].get("any_late_handoff"),
            "n_payment_rows": facts["payment"].get("n_payment_rows"),
            "reconciled": facts["payment"].get("reconciled"),
            "automated_gate_violations": violations,
        }
        return self.ask_llm_json(
            system=SYSTEM,
            user=json.dumps(summary, ensure_ascii=False, indent=2),
            schema_hint='{"approve": true, "note": "..."}',
            default={"approve": not violations, "note": "llm_skipped"},
            tag="verifier",
        )

"""Coordinator Agent — điều phối, gom blackboard, lắp output, ghi file.

Coordinator KHÔNG sửa nội dung facts: chỉ định tuyến, ghép và ghi.
Luồng: fan-out 4 agent tầng 1 (song song) -> Policy -> Verifier (repair tối đa 2 vòng).
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

from .. import config
from ..bus import A2AMessage, MessageBus
from ..config import CURRENCY, LIMITS, OUTPUT_DIR, POLICY_VERSION
from .base import BaseAgent
from .customer_agent import CustomerAgent
from .delivery_agent import DeliveryAgent
from .order_agent import OrderProductAgent
from .payment_agent import PaymentAgent
from .policy_agent import PolicyAgent
from .verifier_agent import VerifierAgent

MAX_REPAIR_ROUNDS = 2

SYSTEM = (
    "Bạn là Coordinator Agent. Nhiệm vụ: lập kế hoạch giao việc cho các agent chuyên "
    "trách dựa trên investigation_scope của case. Chỉ trả JSON danh sách agent."
)

TIER1_AGENTS = ("customer_agent", "order_agent", "payment_agent", "delivery_agent")


class CoordinatorAgent(BaseAgent):
    name = "coordinator"
    uses_llm = True

    def __init__(self, bus: MessageBus, llm_enabled: Optional[bool] = None) -> None:
        super().__init__(llm_enabled=llm_enabled)
        self.bus = bus

    # ------------------------------------------------------------------
    def process_case(self, case: Dict[str, Any]) -> Dict[str, Any]:
        """Điểm vào cho 1 case. Trả về {'output':..., 'meta':...}."""
        case_id = case["case_id"]
        self.bus.reset_case(case_id)
        self._tools_called = []
        self._llm_calls = 0
        self._fallbacks = []

        order_id = case["customer_request"]["claimed_order_id"]
        scope = case.get("investigation_scope", {}) or {}
        include_customer = bool(scope.get("include_customer_history", True))
        include_product = bool(scope.get("include_product_context", True))

        policy_ok = case.get("policy_version") == POLICY_VERSION
        if not policy_ok:
            self._fallbacks.append(f"policy_version:{case.get('policy_version')}")

        # ---- LLM lập kế hoạch handoff -----------------------------------
        plan = self._plan(case_id, order_id, include_customer, include_product)

        # ---- tầng 1: fan-out song song ------------------------------------
        payloads = {
            "customer_agent": {
                "order_id": order_id,
                "include_customer_history": include_customer,
            },
            "order_agent": {
                "order_id": order_id,
                "include_product_context": include_product,
            },
            "payment_agent": {"order_id": order_id},
            "delivery_agent": {"order_id": order_id},
        }
        results = self._fanout(case_id, plan, payloads)

        # ---- gom blackboard ----------------------------------------------
        order_res = results["order_agent"]
        facts: Dict[str, Any] = {
            "case_id": case_id,
            "order_id": order_id,
            "customer": results["customer_agent"],
            "order": order_res["order"],
            "items": order_res["items"],
            "products": order_res["products"],
            "payment": results["payment_agent"],
            "delivery": results["delivery_agent"],
        }

        bb_msg = A2AMessage(
            msg_id=self.bus.next_msg_id(case_id),
            case_id=case_id,
            sender="coordinator",
            recipient="blackboard",
            type="task_result",
            payload={"blackboard_keys": sorted(facts.keys()), "order_id": order_id},
            agent_meta={"note": "tier-1 fan-in complete"},
        )
        self.bus.log(bb_msg)

        # ---- tầng 2 + 3: policy -> verifier (repair loop) --------------------
        repair_request: Optional[Dict[str, Any]] = None
        decision: Dict[str, Any] = {}
        verdict: Dict[str, Any] = {}
        output: Dict[str, Any] = {}

        for rnd in range(MAX_REPAIR_ROUNDS + 1):
            pol = self.bus.send(
                case_id,
                "coordinator",
                "policy_agent",
                {"facts": facts, "repair_request": repair_request, "repair_round": rnd},
                msg_type="repair_request" if repair_request else "task_request",
            )
            if pol.type == "error":
                raise RuntimeError(f"policy_agent failed: {pol.payload.get('error')}")
            decision = pol.payload

            output = self.assemble(case_id, facts, decision)

            ver = self.bus.send(
                case_id,
                "coordinator",
                "verifier_agent",
                {"output": output, "facts": facts, "case_id": case_id},
            )
            if ver.type == "error":
                raise RuntimeError(f"verifier_agent failed: {ver.payload.get('error')}")
            verdict = ver.payload
            output = verdict.get("output", output)

            if verdict.get("ok") or not verdict.get("repairable") or rnd == MAX_REPAIR_ROUNDS:
                break
            repair_request = {
                "violations": verdict.get("violations", []),
                "round": rnd + 1,
            }

        meta = {
            "case_id": case_id,
            "order_id": order_id,
            "plan": plan,
            "primary_issue": output.get("case_assessment", {}).get("primary_issue"),
            "verifier_ok": verdict.get("ok"),
            "violations": verdict.get("violations", []),
            "policy_drift": decision.get("drift", []),
            "llm_primary_issue": decision.get("llm_primary_issue"),
            "baseline_primary_issue": decision.get("baseline_primary_issue"),
            "fallbacks": self._fallbacks,
            "policy_version_ok": policy_ok,
        }

        done = A2AMessage(
            msg_id=self.bus.next_msg_id(case_id),
            case_id=case_id,
            sender="coordinator",
            recipient="output_writer",
            type="task_result",
            payload={
                "primary_issue": meta["primary_issue"],
                "verifier_ok": meta["verifier_ok"],
                "violations": meta["violations"],
                "policy_drift": meta["policy_drift"],
            },
            agent_meta={"llm_enabled": bool(self.llm_enabled)},
        )
        self.bus.log(done)

        return {"output": output, "meta": meta}

    # ------------------------------------------------------------------
    def _plan(self, case_id, order_id, include_customer, include_product) -> List[str]:
        default = list(TIER1_AGENTS)
        answer = self.ask_llm_json(
            system=SYSTEM,
            user=(
                f"Case {case_id}, order_id={order_id}. "
                f"include_customer_history={include_customer}, "
                f"include_product_context={include_product}. "
                "Các agent khả dụng ở tầng retrieval: customer_agent, order_agent, "
                "payment_agent, delivery_agent. Luôn cần order_agent, payment_agent, "
                "delivery_agent."
            ),
            schema_hint='{"agents": ["customer_agent", "order_agent", "payment_agent", "delivery_agent"]}',
            default={"agents": default},
            tag="plan",
        )
        agents = answer.get("agents")
        if not isinstance(agents, list):
            return default
        chosen = [a for a in agents if a in TIER1_AGENTS]
        # 3 agent bắt buộc — LLM không được phép bỏ, nếu bỏ thì bù lại
        for required in ("order_agent", "payment_agent", "delivery_agent"):
            if required not in chosen:
                chosen.append(required)
                self._fallbacks.append(f"plan_missing:{required}")
        if include_customer and "customer_agent" not in chosen:
            chosen.append("customer_agent")
            self._fallbacks.append("plan_missing:customer_agent")
        if "customer_agent" not in chosen:
            chosen.append("customer_agent")  # vẫn cần customer_unique_id
        return [a for a in TIER1_AGENTS if a in chosen]

    def _fanout(self, case_id, plan, payloads) -> Dict[str, Any]:
        targets = [a for a in TIER1_AGENTS if a in plan] or list(TIER1_AGENTS)

        def _call(agent_name: str):
            msg = self.bus.send(case_id, "coordinator", agent_name, payloads[agent_name])
            if msg.type == "error":
                raise RuntimeError(f"{agent_name} failed: {msg.payload.get('error')}")
            return agent_name, msg.payload

        results: Dict[str, Any] = {}
        if config.TIER1_PARALLEL and len(targets) > 1:
            with ThreadPoolExecutor(max_workers=len(targets)) as pool:
                for name, payload in pool.map(_call, targets):
                    results[name] = payload
        else:
            for name in targets:
                n, payload = _call(name)
                results[n] = payload
        return results

    # ------------------------------------------------------------------ assemble
    @staticmethod
    def assemble(case_id: str, facts: Dict[str, Any], decision: Dict[str, Any]) -> Dict[str, Any]:
        """Ghép output cuối. Mọi giá trị copy nguyên vẹn từ facts/decision."""
        order_id = facts["order_id"]
        customer = facts["customer"]
        items = facts["items"]
        products = facts["products"]
        payment = facts["payment"]
        delivery = facts["delivery"]

        item_ids = items["item_ids"][: LIMITS["item_ids"]]
        seller_ids = items["seller_ids_ordered"][: LIMITS["seller_ids"]]
        payment_ids = payment["payment_ids"][: LIMITS["payment_ids"]]

        # -------- evidence_ids: order -> item -> payment -> seller chịu trách nhiệm -> policy
        evidence: List[str] = [f"order:{order_id}"]
        evidence += [f"item:{order_id}:{i['order_item_id']}" for i in items["items"]]
        evidence += [f"payment:{order_id}:{p.split(':')[-1]}" for p in payment["payment_ids"]]
        evidence += [f"seller:{sid}" for sid in decision.get("responsible_seller_ids", [])]
        evidence += [f"policy:{c}" for c in decision.get("cause_codes", [])]
        evidence = list(dict.fromkeys(evidence))[: LIMITS["evidence_ids"]]

        return {
            "case_id": case_id,
            "case_assessment": {
                "primary_issue": decision["primary_issue"],
                "secondary_issues": decision["secondary_issues"],
                "case_status": decision["case_status"],
                "confidence": decision["confidence"],
            },
            "affected_entities": {
                "order_ids": [order_id],
                "item_ids": item_ids,
                "seller_ids": seller_ids,
                "payment_ids": payment_ids,
            },
            "customer_context": {
                "customer_unique_id": customer.get("customer_unique_id"),
                "related_order_ids": (customer.get("related_order_ids") or [])[
                    : LIMITS["related_order_ids"]
                ],
            },
            "product_context": {
                "product_ids": items["product_ids_ordered"][: LIMITS["product_ids"]],
                "category_names": products["category_names_ordered"][: LIMITS["category_names"]],
            },
            "delivery_analysis": {
                "delivered_at": delivery["delivered_at"],
                "estimated_delivery_at": delivery["estimated_delivery_at"],
                "carrier_handoff_at": delivery["carrier_handoff_at"],
                "delivery_variance_hours": delivery["delivery_variance_hours"],
                "seller_handoff_analysis": delivery["seller_handoff_analysis"],
                "late_handoff_seller_ids": delivery["late_handoff_seller_ids"],
            },
            "payment_reconciliation": {
                "currency": CURRENCY,
                "item_total_brl": payment["item_total_brl"],
                "freight_total_brl": payment["freight_total_brl"],
                "expected_total_brl": payment["expected_total_brl"],
                "payment_total_brl": payment["payment_total_brl"],
                "difference_brl": payment["difference_brl"],
                "reconciled": payment["reconciled"],
                "payment_types": payment["payment_types"],
            },
            "root_cause_analysis": {
                "ranked_causes": decision["ranked_causes"],
                "responsible_parties": decision["responsible_parties"],
            },
            "evidence_ids": evidence,
            "financial_resolution": {
                "currency": CURRENCY,
                "recommended_refund_brl": decision["recommended_refund_brl"],
            },
            "resolution_actions": decision["resolution_actions"],
        }


def build_system(llm_enabled: bool = True, tracer=None) -> CoordinatorAgent:
    """Dựng bus + đăng ký 6 agent worker, trả về coordinator."""
    bus = MessageBus(tracer=tracer)
    for agent in (
        CustomerAgent(llm_enabled=llm_enabled),
        OrderProductAgent(llm_enabled=llm_enabled),
        PaymentAgent(llm_enabled=llm_enabled),
        DeliveryAgent(llm_enabled=llm_enabled),
        PolicyAgent(llm_enabled=llm_enabled),
        VerifierAgent(llm_enabled=llm_enabled),
    ):
        bus.register(agent)
    coordinator = CoordinatorAgent(bus, llm_enabled=llm_enabled)
    bus.register(coordinator)
    return coordinator


def write_output(case_id: str, output: Dict[str, Any], out_dir=OUTPUT_DIR) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{case_id}.json"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(output, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

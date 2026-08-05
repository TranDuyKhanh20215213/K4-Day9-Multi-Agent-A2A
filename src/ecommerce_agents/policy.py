from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .llm import GroqPolicyModel, ModelCallError
from .utils import round_money


Condition = Callable[[dict[str, Any]], bool]
DecisionBuilder = Callable[[dict[str, Any]], dict[str, Any]]


@dataclass(frozen=True)
class PolicyRule:
    issue: str
    root_cause: str
    condition: Condition
    build: DecisionBuilder


def _payment_total(ctx: dict[str, Any]) -> float:
    return ctx["payment"]["payment_total_brl"]


def _freight_total(ctx: dict[str, Any]) -> float:
    return ctx["payment"]["freight_total_brl"]


def _platform_decision(ctx: dict[str, Any], issue: str, root_cause: str) -> dict[str, Any]:
    return _decision(
        issue=issue,
        root_cause=root_cause,
        responsible_parties=[{"party_type": "platform", "party_id": "OLIST_PLATFORM"}],
        refund=round_money(_payment_total(ctx)),
        primary_action="issue_full_refund",
        confidence=0.95,
    )


def _seller_late_decision(ctx: dict[str, Any]) -> dict[str, Any]:
    sellers = ctx["delivery"]["late_handoff_seller_ids"][:3]
    return _decision(
        issue="late_delivery_seller",
        root_cause="SELLER_HANDOFF_AFTER_LIMIT",
        responsible_parties=[{"party_type": "seller", "party_id": seller_id} for seller_id in sellers],
        refund=round_money(_freight_total(ctx)),
        primary_action="refund_freight",
        confidence=0.94,
    )


def _logistics_late_decision(ctx: dict[str, Any]) -> dict[str, Any]:
    return _decision(
        issue="late_delivery_logistics",
        root_cause="CARRIER_DELIVERED_AFTER_ESTIMATE",
        responsible_parties=[{"party_type": "logistics_provider", "party_id": "LOGISTICS_PROVIDER"}],
        refund=round_money(_freight_total(ctx)),
        primary_action="refund_freight",
        confidence=0.92,
    )


def _valid_split_decision(ctx: dict[str, Any]) -> dict[str, Any]:
    return _decision(
        issue="valid_split_payment",
        root_cause="MULTIPLE_PAYMENTS_RECONCILED",
        responsible_parties=[],
        refund=0,
        primary_action="explain_valid_split_payment",
        confidence=0.91,
    )


def _unsupported_decision(ctx: dict[str, Any]) -> dict[str, Any]:
    return _decision(
        issue="unsupported_late_claim",
        root_cause="DELIVERY_WITHIN_ESTIMATE",
        responsible_parties=[],
        refund=0,
        primary_action="reject_late_refund",
        confidence=0.88,
    )


def _decision(
    issue: str,
    root_cause: str,
    responsible_parties: list[dict[str, str]],
    refund: float,
    primary_action: str,
    confidence: float,
) -> dict[str, Any]:
    return {
        "primary_issue": issue,
        "case_status": "action_required" if refund > 0 else "no_action",
        "confidence": confidence,
        "root_cause": root_cause,
        "responsible_parties": responsible_parties[:3],
        "recommended_refund_brl": round_money(refund),
        "primary_action": primary_action,
    }


POLICY_RULES: list[PolicyRule] = [
    PolicyRule(
        issue="canceled_order_paid",
        root_cause="ORDER_CANCELED_AFTER_PAYMENT",
        condition=lambda ctx: ctx["order"].get("order_status") == "canceled" and _payment_total(ctx) > 0,
        build=lambda ctx: _platform_decision(ctx, "canceled_order_paid", "ORDER_CANCELED_AFTER_PAYMENT"),
    ),
    PolicyRule(
        issue="unavailable_order_paid",
        root_cause="ORDER_UNAVAILABLE_AFTER_PAYMENT",
        condition=lambda ctx: ctx["order"].get("order_status") == "unavailable" and _payment_total(ctx) > 0,
        build=lambda ctx: _platform_decision(ctx, "unavailable_order_paid", "ORDER_UNAVAILABLE_AFTER_PAYMENT"),
    ),
    PolicyRule(
        issue="late_delivery_seller",
        root_cause="SELLER_HANDOFF_AFTER_LIMIT",
        condition=lambda ctx: (ctx["delivery"]["delivery_variance_hours"] or 0) > 0
        and bool(ctx["delivery"]["late_handoff_seller_ids"]),
        build=_seller_late_decision,
    ),
    PolicyRule(
        issue="late_delivery_logistics",
        root_cause="CARRIER_DELIVERED_AFTER_ESTIMATE",
        condition=lambda ctx: (ctx["delivery"]["delivery_variance_hours"] or 0) > 0
        and not ctx["delivery"]["late_handoff_seller_ids"],
        build=_logistics_late_decision,
    ),
    PolicyRule(
        issue="valid_split_payment",
        root_cause="MULTIPLE_PAYMENTS_RECONCILED",
        condition=lambda ctx: ctx["payment"]["flags"]["split_payment"] and ctx["payment"]["reconciled"] is True,
        build=_valid_split_decision,
    ),
]


class PolicyAgent:
    name = "policy_agent"

    def __init__(self, model: GroqPolicyModel | None = None):
        self.model = model

    def run(self, context: dict[str, Any], secondary_issues: list[str]) -> dict[str, Any]:
        matched_rule: PolicyRule | None = None
        for rule in POLICY_RULES:
            if rule.condition(context):
                matched_rule = rule
                decision = rule.build(context)
                break
        else:
            decision = _unsupported_decision(context)

        model_audit = self._consult_model(context, decision)
        if model_audit["accepted"]:
            decision["confidence"] = model_audit["confidence"]

        actions = self._actions(decision["primary_issue"], decision["primary_action"], secondary_issues, decision)
        return {
            "case_assessment": {
                "primary_issue": decision["primary_issue"],
                "secondary_issues": secondary_issues,
                "case_status": decision["case_status"],
                "confidence": decision["confidence"],
            },
            "root_cause_analysis": {
                "ranked_causes": [{"cause_code": decision["root_cause"], "rank": 1}],
                "responsible_parties": decision["responsible_parties"],
            },
            "financial_resolution": {
                "currency": "BRL",
                "recommended_refund_brl": decision["recommended_refund_brl"],
            },
            "resolution_actions": actions,
            "_model_audit": model_audit,
            "_matched_policy_rule": matched_rule.issue if matched_rule else "default",
        }

    def _consult_model(self, context: dict[str, Any], expected: dict[str, Any]) -> dict[str, Any]:
        if self.model is None:
            return {
                "status": "disabled",
                "accepted": False,
                "primary_issue": None,
                "root_cause": None,
                "recommended_action": None,
                "confidence": expected["confidence"],
                "rationale": "",
                "usage": {},
            }

        facts = {
            "order_status": context["order"].get("order_status"),
            "is_paid": context["payment"]["payment_total_brl"] > 0,
            "has_split_payment": len(context["payment"]["payments"]) >= 2,
            "reconciled": context["payment"]["reconciled"],
            "delivered_late": (context["delivery"]["delivery_variance_hours"] or 0) > 0,
            "has_late_handoff_seller": bool(context["delivery"]["late_handoff_seller_ids"]),
        }
        try:
            proposal = self.model.decide(facts)
        except ModelCallError as exc:
            return {
                "status": "error_fallback",
                "accepted": False,
                "primary_issue": None,
                "root_cause": None,
                "recommended_action": None,
                "confidence": expected["confidence"],
                "rationale": str(exc)[:300],
                "usage": {},
            }

        accepted = (
            proposal.primary_issue == expected["primary_issue"]
            and proposal.root_cause == expected["root_cause"]
            and proposal.recommended_action == expected["primary_action"]
        )
        return {
            "status": "accepted" if accepted else "rejected_fallback",
            "accepted": accepted,
            "primary_issue": proposal.primary_issue,
            "root_cause": proposal.root_cause,
            "recommended_action": proposal.recommended_action,
            "confidence": proposal.confidence if accepted else expected["confidence"],
            "rationale": proposal.rationale,
            "usage": proposal.usage,
        }

    @staticmethod
    def _actions(
        primary_issue: str,
        primary_action: str,
        secondary_issues: list[str],
        decision: dict[str, Any],
    ) -> list[str]:
        actions = [primary_action]
        if primary_issue == "late_delivery_seller":
            actions.append("review_seller_handoff")
        elif primary_issue == "late_delivery_logistics":
            actions.append("review_carrier_delay")

        if decision["recommended_refund_brl"] > 0:
            actions.append("verify_refund_completion")
        if "multi_seller_order" in secondary_issues:
            actions.append("coordinate_multi_seller_case")
        if "split_payment" in secondary_issues and primary_issue != "valid_split_payment":
            actions.append("verify_payment_allocation")
        return actions[:5]

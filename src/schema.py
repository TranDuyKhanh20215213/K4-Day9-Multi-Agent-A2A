"""Pydantic model của output — nguồn chân lý duy nhất về schema (README §6)."""
from __future__ import annotations

import re
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

PRIMARY_ISSUES = (
    "canceled_order_paid",
    "unavailable_order_paid",
    "late_delivery_seller",
    "late_delivery_logistics",
    "valid_split_payment",
    "unsupported_late_claim",
)

SECONDARY_ISSUE_ORDER = (
    "multi_item_order",
    "multi_seller_order",
    "split_payment",
    "repeat_customer",
    "multiple_categories",
)

PAYMENT_TYPES_VALID = (
    "credit_card",
    "boleto",
    "voucher",
    "debit_card",
    "not_defined",
)

ROOT_CAUSE_CODES = (
    "SELLER_HANDOFF_AFTER_LIMIT",
    "CARRIER_DELIVERED_AFTER_ESTIMATE",
    "ORDER_CANCELED_AFTER_PAYMENT",
    "ORDER_UNAVAILABLE_AFTER_PAYMENT",
    "MULTIPLE_PAYMENTS_RECONCILED",
    "DELIVERY_WITHIN_ESTIMATE",
)

RESOLUTION_ACTIONS = (
    "issue_full_refund",
    "refund_freight",
    "explain_valid_split_payment",
    "reject_late_refund",
    "review_seller_handoff",
    "review_carrier_delay",
    "verify_refund_completion",
    "coordinate_multi_seller_case",
    "verify_payment_allocation",
)

PARTY_TYPES = ("platform", "seller", "logistics_provider")

TS_REGEX = r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CaseAssessment(_Strict):
    primary_issue: Literal[PRIMARY_ISSUES]  # type: ignore[valid-type]
    secondary_issues: List[Literal[SECONDARY_ISSUE_ORDER]] = Field(default_factory=list, max_length=5)  # type: ignore[valid-type]
    case_status: Literal["action_required", "no_action"]
    confidence: float = Field(ge=0.0, le=1.0)

    @field_validator("secondary_issues")
    @classmethod
    def validate_secondary_issues_order(cls, v: List[str]) -> List[str]:
        """Verify secondary_issues là subsequence đúng thứ tự của SECONDARY_ISSUE_ORDER."""
        if not v:  # Empty list là OK
            return v

        # Lấy positions của mỗi issue trong expected order
        positions = []
        for issue in v:
            if issue not in SECONDARY_ISSUE_ORDER:
                raise ValueError(f"Invalid secondary issue: {issue}. Must be one of {SECONDARY_ISSUE_ORDER}")
            positions.append(SECONDARY_ISSUE_ORDER.index(issue))

        # Kiểm tra positions phải tăng dần (subsequence, không thể reverse)
        if positions != sorted(positions):
            raise ValueError(
                f"secondary_issues must be in order {SECONDARY_ISSUE_ORDER}, "
                f"but got {v} with positions {positions}"
            )

        return v


class AffectedEntities(_Strict):
    order_ids: List[str] = Field(default_factory=list, max_length=5)
    item_ids: List[str] = Field(default_factory=list, max_length=5)
    seller_ids: List[str] = Field(default_factory=list, max_length=3)
    payment_ids: List[str] = Field(default_factory=list, max_length=5)


class CustomerContext(_Strict):
    customer_unique_id: Optional[str] = None
    related_order_ids: List[str] = Field(default_factory=list, max_length=5)


class ProductContext(_Strict):
    product_ids: List[str] = Field(default_factory=list, max_length=5)
    category_names: List[str] = Field(default_factory=list, max_length=5)


class SellerHandoff(_Strict):
    seller_id: str
    shipping_limit_at: Optional[str] = Field(default=None, pattern=TS_REGEX)
    handoff_variance_hours: Optional[float] = None
    late_handoff: bool


class DeliveryAnalysis(_Strict):
    delivered_at: Optional[str] = Field(default=None, pattern=TS_REGEX)
    estimated_delivery_at: Optional[str] = Field(default=None, pattern=TS_REGEX)
    carrier_handoff_at: Optional[str] = Field(default=None, pattern=TS_REGEX)
    delivery_variance_hours: Optional[float] = None
    seller_handoff_analysis: List[SellerHandoff] = Field(default_factory=list, max_length=3)
    late_handoff_seller_ids: List[str] = Field(default_factory=list, max_length=3)


class PaymentReconciliation(_Strict):
    currency: Literal["BRL"] = "BRL"
    item_total_brl: Optional[float] = None
    freight_total_brl: Optional[float] = None
    expected_total_brl: Optional[float] = None
    payment_total_brl: Optional[float] = None
    difference_brl: Optional[float] = None
    reconciled: Optional[bool] = None
    payment_types: List[Literal[PAYMENT_TYPES_VALID]] = Field(default_factory=list, max_length=5)  # type: ignore[valid-type]

    @field_validator("payment_types")
    @classmethod
    def validate_payment_types_values(cls, v: List[str]) -> List[str]:
        """Verify payment_types chỉ chứa các giá trị hợp lệ."""
        for pt in v:
            if pt not in PAYMENT_TYPES_VALID:
                raise ValueError(f"Invalid payment_type: {pt}. Must be one of {PAYMENT_TYPES_VALID}")
        return v


class RankedCause(_Strict):
    cause_code: Literal[ROOT_CAUSE_CODES]  # type: ignore[valid-type]
    rank: int = Field(ge=1)


class ResponsibleParty(_Strict):
    party_type: Literal[PARTY_TYPES]  # type: ignore[valid-type]
    party_id: str


class RootCauseAnalysis(_Strict):
    ranked_causes: List[RankedCause] = Field(default_factory=list, max_length=3)
    responsible_parties: List[ResponsibleParty] = Field(default_factory=list, max_length=3)


class FinancialResolution(_Strict):
    currency: Literal["BRL"] = "BRL"
    recommended_refund_brl: float = 0.0


class CaseOutput(_Strict):
    case_id: str
    case_assessment: CaseAssessment
    affected_entities: AffectedEntities
    customer_context: CustomerContext
    product_context: ProductContext
    delivery_analysis: DeliveryAnalysis
    payment_reconciliation: PaymentReconciliation
    root_cause_analysis: RootCauseAnalysis
    evidence_ids: List[str] = Field(default_factory=list, max_length=20)
    financial_resolution: FinancialResolution
    resolution_actions: List[Literal[RESOLUTION_ACTIONS]] = Field(default_factory=list, max_length=5)  # type: ignore[valid-type]

    @field_validator("evidence_ids")
    @classmethod
    def validate_evidence_ids_format(cls, v: List[str]) -> List[str]:
        """Verify evidence_ids đúng format: order:X, item:X:Y, payment:X:Y, seller:X, policy:X."""
        patterns = [
            r"^order:[a-zA-Z0-9]+$",
            r"^item:[a-zA-Z0-9]+:\d+$",
            r"^payment:[a-zA-Z0-9]+:\d+$",
            r"^seller:[a-zA-Z0-9]+$",
            r"^policy:[A-Z_]+$",
        ]

        for eid in v:
            if not any(re.match(pat, eid) for pat in patterns):
                raise ValueError(
                    f"Invalid evidence_id format: {eid}. "
                    f"Must match one of: order:X, item:X:Y, payment:X:Y, seller:X, policy:X"
                )

        return v

    @field_validator("resolution_actions")
    @classmethod
    def validate_resolution_actions_values(cls, v: List[str]) -> List[str]:
        """Verify resolution_actions chỉ chứa các giá trị hợp lệ."""
        for action in v:
            if action not in RESOLUTION_ACTIONS:
                raise ValueError(f"Invalid resolution_action: {action}. Must be one of {RESOLUTION_ACTIONS}")
        return v


def validate_output(payload: dict) -> CaseOutput:
    """Raise pydantic.ValidationError nếu output sai schema."""
    return CaseOutput.model_validate(payload)

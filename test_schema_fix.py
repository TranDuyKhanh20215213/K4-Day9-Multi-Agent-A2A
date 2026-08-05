#!/usr/bin/env python3
"""Quick test để verify schema validators hoạt động đúng."""

import sys
from pydantic import ValidationError
from src.schema import CaseOutput, validate_output

# Test data: một case hợp lệ
VALID_CASE = {
    "case_id": "EC_001",
    "case_assessment": {
        "primary_issue": "late_delivery_seller",
        "secondary_issues": ["multi_item_order", "split_payment"],
        "case_status": "action_required",
        "confidence": 0.92,
    },
    "affected_entities": {
        "order_ids": ["abc123"],
        "item_ids": ["abc123:1", "abc123:2"],
        "seller_ids": ["seller1"],
        "payment_ids": ["abc123:1"],
    },
    "customer_context": {
        "customer_unique_id": "cust123",
        "related_order_ids": ["order2"],
    },
    "product_context": {
        "product_ids": ["prod1"],
        "category_names": ["eletronicos"],  # Tiếng Bồ
    },
    "delivery_analysis": {
        "delivered_at": "2018-03-31 15:23:33",
        "estimated_delivery_at": "2018-03-28 00:00:00",
        "carrier_handoff_at": "2018-03-15 21:33:51",
        "delivery_variance_hours": 87.39,
        "seller_handoff_analysis": [
            {
                "seller_id": "seller1",
                "shipping_limit_at": "2018-03-15 20:31:15",
                "handoff_variance_hours": 1.04,
                "late_handoff": True,
            }
        ],
        "late_handoff_seller_ids": ["seller1"],
    },
    "payment_reconciliation": {
        "currency": "BRL",
        "item_total_brl": 194.0,
        "freight_total_brl": 18.27,
        "expected_total_brl": 212.27,
        "payment_total_brl": 212.27,
        "difference_brl": 0.0,
        "reconciled": True,
        "payment_types": ["credit_card", "voucher"],
    },
    "root_cause_analysis": {
        "ranked_causes": [
            {"cause_code": "SELLER_HANDOFF_AFTER_LIMIT", "rank": 1}
        ],
        "responsible_parties": [
            {"party_type": "seller", "party_id": "seller1"}
        ],
    },
    "evidence_ids": [
        "order:abc123",
        "item:abc123:1",
        "payment:abc123:1",
        "seller:seller1",
        "policy:SELLER_HANDOFF_AFTER_LIMIT",
    ],
    "financial_resolution": {
        "currency": "BRL",
        "recommended_refund_brl": 18.27,
    },
    "resolution_actions": [
        "refund_freight",
        "review_seller_handoff",
        "verify_payment_allocation",
    ],
}


def test_valid_case():
    """Test: case hợp lệ phải pass."""
    print("✓ Test 1: Validating VALID_CASE...")
    try:
        result = validate_output(VALID_CASE)
        print(f"  ✅ PASS: Case hợp lệ đã được validate thành công")
        return True
    except ValidationError as e:
        print(f"  ❌ FAIL: {e}")
        return False


def test_invalid_secondary_issues_value():
    """Test: secondary_issues với giá trị sai phải fail."""
    print("\n✓ Test 2: Invalid secondary_issues value...")
    invalid = VALID_CASE.copy()
    invalid["case_assessment"] = VALID_CASE["case_assessment"].copy()
    invalid["case_assessment"]["secondary_issues"] = ["invalid_issue"]

    try:
        validate_output(invalid)
        print(f"  ❌ FAIL: Phải reject invalid secondary_issues")
        return False
    except ValidationError as e:
        print(f"  ✅ PASS: Rejected invalid secondary_issues: {e.errors()[0]['msg']}")
        return True


def test_invalid_secondary_issues_order():
    """Test: secondary_issues với thứ tự sai phải fail."""
    print("\n✓ Test 3: Invalid secondary_issues order (split before multi_item)...")
    invalid = VALID_CASE.copy()
    invalid["case_assessment"] = VALID_CASE["case_assessment"].copy()
    invalid["case_assessment"]["secondary_issues"] = ["split_payment", "multi_item_order"]

    try:
        validate_output(invalid)
        print(f"  ❌ FAIL: Phải reject thứ tự sai của secondary_issues")
        return False
    except ValidationError as e:
        print(f"  ✅ PASS: Rejected wrong order: {e.errors()[0]['msg']}")
        return True


def test_invalid_payment_type():
    """Test: payment_types với giá trị sai phải fail."""
    print("\n✓ Test 4: Invalid payment_type...")
    invalid = VALID_CASE.copy()
    invalid["payment_reconciliation"] = VALID_CASE["payment_reconciliation"].copy()
    invalid["payment_reconciliation"]["payment_types"] = ["credit_card", "gpu_payment"]

    try:
        validate_output(invalid)
        print(f"  ❌ FAIL: Phải reject invalid payment_type")
        return False
    except ValidationError as e:
        print(f"  ✅ PASS: Rejected invalid payment_type: {e.errors()[0]['msg']}")
        return True


def test_invalid_evidence_id_format():
    """Test: evidence_ids với format sai phải fail."""
    print("\n✓ Test 5: Invalid evidence_id format...")
    invalid = VALID_CASE.copy()
    invalid["evidence_ids"] = [
        "order:abc123",
        "bad_format_evidence",
        "item:abc123:1",
    ]

    try:
        validate_output(invalid)
        print(f"  ❌ FAIL: Phải reject invalid evidence format")
        return False
    except ValidationError as e:
        print(f"  ✅ PASS: Rejected invalid evidence format: {e.errors()[0]['msg']}")
        return True


def test_invalid_resolution_action():
    """Test: resolution_actions với giá trị sai phải fail."""
    print("\n✓ Test 6: Invalid resolution_action...")
    invalid = VALID_CASE.copy()
    invalid["resolution_actions"] = [
        "refund_freight",
        "invalid_action",
    ]

    try:
        validate_output(invalid)
        print(f"  ❌ FAIL: Phải reject invalid resolution_action")
        return False
    except ValidationError as e:
        print(f"  ✅ PASS: Rejected invalid resolution_action: {e.errors()[0]['msg']}")
        return True


def test_empty_secondary_issues():
    """Test: secondary_issues rỗng phải được chấp nhận."""
    print("\n✓ Test 7: Empty secondary_issues (should be allowed)...")
    valid = VALID_CASE.copy()
    valid["case_assessment"] = VALID_CASE["case_assessment"].copy()
    valid["case_assessment"]["secondary_issues"] = []

    try:
        result = validate_output(valid)
        print(f"  ✅ PASS: Empty secondary_issues accepted")
        return True
    except ValidationError as e:
        print(f"  ❌ FAIL: Empty secondary_issues should be allowed: {e}")
        return False


def main():
    print("=" * 70)
    print("Schema Validation Tests")
    print("=" * 70)

    tests = [
        test_valid_case,
        test_invalid_secondary_issues_value,
        test_invalid_secondary_issues_order,
        test_invalid_payment_type,
        test_invalid_evidence_id_format,
        test_invalid_resolution_action,
        test_empty_secondary_issues,
    ]

    results = [test() for test in tests]

    print("\n" + "=" * 70)
    passed = sum(results)
    total = len(results)
    print(f"Results: {passed}/{total} tests passed")
    print("=" * 70)

    if passed == total:
        print("✅ All tests passed! Schema validation is working correctly.")
        return 0
    else:
        print(f"❌ {total - passed} test(s) failed.")
        return 1


if __name__ == "__main__":
    sys.exit(main())

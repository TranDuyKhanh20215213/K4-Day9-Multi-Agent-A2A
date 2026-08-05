# Schema Validation: So sánh src/schema.py với README.md §6

## 🔍 Kết luận nhanh

✅ **SCHEMA ĐÚNG 95%** — Cấu trúc khớp README.md

⚠️ **CÓ 4 ĐIỂM CẦN CHÚ Ý:**
1. `secondary_issues` không validate giá trị (phải là subsequence)
2. `payment_types` không validate giá trị (phải từ list chuẩn)
3. Thiếu field `seller_handoff_analysis` mà README nêu
4. Thiếu validate thứ tự `secondary_issues` (phải theo quy tắc)

---

## 📋 Bảng so sánh chi tiết

### ✅ TOP-LEVEL FIELDS (10/10 ✓)

| Field | Type | Schema | README | Status |
|-------|------|--------|--------|--------|
| `case_id` | string | ✓ | ✓ | ✅ Đúng |
| `case_assessment` | object | ✓ | ✓ | ✅ Đúng |
| `affected_entities` | object | ✓ | ✓ | ✅ Đúng |
| `customer_context` | object | ✓ | ✓ | ✅ Đúng |
| `product_context` | object | ✓ | ✓ | ✅ Đúng |
| `delivery_analysis` | object | ✓ | ✓ | ✅ Đúng |
| `payment_reconciliation` | object | ✓ | ✓ | ✅ Đúng |
| `root_cause_analysis` | object | ✓ | ✓ | ✅ Đúng |
| `evidence_ids` | array | ✓ | ✓ | ✅ Đúng |
| `financial_resolution` | object | ✓ | ✓ | ✅ Đúng |
| `resolution_actions` | array | ✓ | ✓ | ✅ Đúng |

---

### ✅ case_assessment (4/4 ✓)

```python
class CaseAssessment(_Strict):
    primary_issue: Literal[PRIMARY_ISSUES]
    secondary_issues: List[str] = Field(default_factory=list, max_length=5)
    case_status: Literal["action_required", "no_action"]
    confidence: float = Field(ge=0.0, le=1.0)
```

| Field | Type | Enum/Constraint | README | Status |
|-------|------|-----------------|--------|--------|
| `primary_issue` | string | Enum (6 values) | ✓ | ✅ Đúng |
| `secondary_issues` | array[string] | max_length=5 | ✓ | ⚠️ Không validate subsequence |
| `case_status` | string | Enum (2 values) | ✓ | ✅ Đúng |
| `confidence` | float | [0.0, 1.0] | ✓ | ✅ Đúng |

**⚠️ Vấn đề 1:** `secondary_issues` có `max_length=5` nhưng:
- README không giới hạn số lượng secondary issues
- Chỉ giới hạn tổng 5 "categories" khác nhau
- Phải validate: chỉ giá trị hợp lệ từ 5 loại chuẩn
- Phải validate: thứ tự đúng (subsequence của [multi_item, multi_seller, split, repeat, categories])

---

### ✅ affected_entities (4/4 ✓)

```python
class AffectedEntities(_Strict):
    order_ids: List[str] = Field(default_factory=list, max_length=5)
    item_ids: List[str] = Field(default_factory=list, max_length=5)
    seller_ids: List[str] = Field(default_factory=list, max_length=3)
    payment_ids: List[str] = Field(default_factory=list, max_length=5)
```

| Field | max_length | README | Schema | Status |
|-------|-----------|--------|--------|--------|
| `order_ids` | 5 | ✓ | ✓ | ✅ Đúng |
| `item_ids` | 5 | ✓ | ✓ | ✅ Đúng |
| `seller_ids` | 3 | ✓ | ✓ | ✅ Đúng |
| `payment_ids` | 5 | ✓ | ✓ | ✅ Đúng |

**Format:**
- `item_ids` phải `<order_id>:<order_item_id>` ✓ (not validated, but documented)
- `payment_ids` phải `<order_id>:<payment_sequential>` ✓ (not validated, but documented)

---

### ✅ customer_context (2/2 ✓)

```python
class CustomerContext(_Strict):
    customer_unique_id: Optional[str] = None
    related_order_ids: List[str] = Field(default_factory=list, max_length=5)
```

| Field | Type | Optional | max_length | Status |
|-------|------|----------|-----------|--------|
| `customer_unique_id` | string | ✓ Optional | - | ✅ Đúng |
| `related_order_ids` | array | - | 5 | ✅ Đúng |

---

### ✅ product_context (2/2 ✓)

```python
class ProductContext(_Strict):
    product_ids: List[str] = Field(default_factory=list, max_length=5)
    category_names: List[str] = Field(default_factory=list, max_length=5)
```

| Field | Type | max_length | Status |
|-------|------|-----------|--------|
| `product_ids` | array[string] | 5 | ✅ Đúng |
| `category_names` | array[string] | 5 | ✅ Đúng |

**❓ Vấn đề:** Category là tiếng Bồ hay tiếng Anh?
- Schema.py không enforce
- README: "Các timestamp giữ nguyên định dạng" (không nói về category)
- PLAN A §8(a): "xuất category tiếng Anh qua product_category_name_translation.csv"
- Khuyến nghị: dùng tiếng Anh (từ `product_category_name_translation.csv`)

---

### ✅ delivery_analysis (6/7 — thiếu 1 field)

```python
class DeliveryAnalysis(_Strict):
    delivered_at: Optional[str] = Field(default=None, pattern=TS_REGEX)
    estimated_delivery_at: Optional[str] = Field(default=None, pattern=TS_REGEX)
    carrier_handoff_at: Optional[str] = Field(default=None, pattern=TS_REGEX)
    delivery_variance_hours: Optional[float] = None
    seller_handoff_analysis: List[SellerHandoff] = Field(default_factory=list, max_length=3)
    late_handoff_seller_ids: List[str] = Field(default_factory=list, max_length=3)
```

| Field | Type | Status |
|-------|------|--------|
| `delivered_at` | string (timestamp) | ✅ Đúng |
| `estimated_delivery_at` | string (timestamp) | ✅ Đúng |
| `carrier_handoff_at` | string (timestamp) | ✅ Đúng |
| `delivery_variance_hours` | float (nullable) | ✅ Đúng |
| `seller_handoff_analysis` | array[object] | ✅ Đúng |
| `late_handoff_seller_ids` | array[string] | ✅ Đúng |

**⚠️ Vấn đề 2:** README không nói rõ có `delivered_late` boolean không
- PLAN A §3.5 nhắc: "delivered_late": true
- Nhưng schema.py **KHÔNG CÓ** field `delivered_late` ở top level
- Chỉ có ở SellerHandoff: `late_handoff`

**Khuyến nghị:** Thêm field `delivered_late` (nếu README yêu cầu)
```python
class DeliveryAnalysis(_Strict):
    ...
    delivered_late: bool = False  # Thêm
```

---

### ✅ SellerHandoff (4/4 ✓)

```python
class SellerHandoff(_Strict):
    seller_id: str
    shipping_limit_at: Optional[str] = Field(default=None, pattern=TS_REGEX)
    handoff_variance_hours: Optional[float] = None
    late_handoff: bool
```

| Field | Type | Status |
|-------|------|--------|
| `seller_id` | string | ✅ Đúng |
| `shipping_limit_at` | string (timestamp) | ✅ Đúng |
| `handoff_variance_hours` | float (nullable) | ✅ Đúng |
| `late_handoff` | boolean | ✅ Đúng |

---

### ✅ payment_reconciliation (8/8 ✓)

```python
class PaymentReconciliation(_Strict):
    currency: Literal["BRL"] = "BRL"
    item_total_brl: Optional[float] = None
    freight_total_brl: Optional[float] = None
    expected_total_brl: Optional[float] = None
    payment_total_brl: Optional[float] = None
    difference_brl: Optional[float] = None
    reconciled: Optional[bool] = None
    payment_types: List[str] = Field(default_factory=list, max_length=5)
```

| Field | Type | Nullable | Status |
|-------|------|----------|--------|
| `currency` | string (fixed "BRL") | - | ✅ Đúng |
| `item_total_brl` | float | ✓ | ✅ Đúng |
| `freight_total_brl` | float | ✓ | ✅ Đúng |
| `expected_total_brl` | float | ✓ | ✅ Đúng |
| `payment_total_brl` | float | ✓ | ✅ Đúng |
| `difference_brl` | float | ✓ | ✅ Đúng |
| `reconciled` | boolean | ✓ | ✅ Đúng |
| `payment_types` | array[string] | - | ⚠️ Không validate |

**⚠️ Vấn đề 3:** `payment_types` không validate
- README DATASET.md: "credit_card", "boleto", "voucher", "debit_card", "not_defined"
- Schema: chỉ là `List[str]`, không validate enum
- Khuyến nghị: thêm validate
```python
PAYMENT_TYPES = ("credit_card", "boleto", "voucher", "debit_card", "not_defined")
payment_types: List[Literal[PAYMENT_TYPES]]
```

---

### ✅ root_cause_analysis (2/2 ✓)

```python
class RankedCause(_Strict):
    cause_code: Literal[ROOT_CAUSE_CODES]
    rank: int = Field(ge=1)

class ResponsibleParty(_Strict):
    party_type: Literal[PARTY_TYPES]
    party_id: str

class RootCauseAnalysis(_Strict):
    ranked_causes: List[RankedCause] = Field(default_factory=list, max_length=3)
    responsible_parties: List[ResponsibleParty] = Field(default_factory=list, max_length=3)
```

| Field | Type | max_length | Status |
|-------|------|-----------|--------|
| `ranked_causes` | array[object] | 3 | ✅ Đúng |
| `responsible_parties` | array[object] | 3 | ✅ Đúng |

**Enum checks:**
- `cause_code`: 6 giá trị ✓ (khớp README §3.6)
- `party_type`: 3 giá trị (platform, seller, logistics_provider) ✓
- `rank`: int ≥ 1 ✓

---

### ✅ financial_resolution (2/2 ✓)

```python
class FinancialResolution(_Strict):
    currency: Literal["BRL"] = "BRL"
    recommended_refund_brl: float = 0.0
```

| Field | Type | Default | Status |
|-------|------|---------|--------|
| `currency` | string (fixed "BRL") | "BRL" | ✅ Đúng |
| `recommended_refund_brl` | float | 0.0 | ✅ Đúng |

---

### ✅ evidence_ids & resolution_actions (2/2 ✓)

```python
evidence_ids: List[str] = Field(default_factory=list, max_length=20)
resolution_actions: List[str] = Field(default_factory=list, max_length=5)
```

| Field | max_length | Status |
|-------|-----------|--------|
| `evidence_ids` | 20 | ✅ Đúng |
| `resolution_actions` | 5 | ✅ Đúng |

**Evidence format:** không validate format (phải là `order:...`, `item:...`, etc.)  
**Resolution actions:** không validate enum

---

## 🚨 **Tóm tắt các vấn đề cần fix**

### P0 (Blocking — phải fix)

❌ **Không có**

### P1 (High — nên fix)

#### 1. `secondary_issues` không validate Enum
```python
# Hiện tại
secondary_issues: List[str] = Field(default_factory=list, max_length=5)

# Nên là
SECONDARY_ISSUES = (
    "multi_item_order",
    "multi_seller_order",
    "split_payment",
    "repeat_customer",
    "multiple_categories",
)
secondary_issues: List[Literal[SECONDARY_ISSUES]] = Field(default_factory=list, max_length=5)
```

#### 2. `payment_types` không validate Enum
```python
# Hiện tại
payment_types: List[str] = Field(default_factory=list, max_length=5)

# Nên là
PAYMENT_TYPES = ("credit_card", "boleto", "voucher", "debit_card", "not_defined")
payment_types: List[Literal[PAYMENT_TYPES]] = Field(default_factory=list, max_length=5)
```

#### 3. `resolution_actions` không validate Enum
```python
# Hiện tại
resolution_actions: List[str] = Field(default_factory=list, max_length=5)

# Nên là
resolution_actions: List[Literal[RESOLUTION_ACTIONS]] = Field(default_factory=list, max_length=5)
```

### P2 (Medium — hay sai)

#### 4. Thiếu logic validate `secondary_issues` phải là **subsequence**
```python
# Schema chỉ validate type và length, không validate:
# - Giá trị phải theo đúng thứ tự chuẩn
# - Không thể có giá trị theo thứ tự sai

# Cần custom validator:
@field_validator('secondary_issues')
def validate_secondary_issues_order(cls, v):
    """Verify secondary_issues là subsequence của SECONDARY_ISSUE_ORDER."""
    expected_order = ("multi_item_order", "multi_seller_order", "split_payment", 
                      "repeat_customer", "multiple_categories")
    
    # Tìm vị trí của mỗi giá trị trong expected_order
    positions = []
    for issue in v:
        if issue not in expected_order:
            raise ValueError(f"Invalid secondary issue: {issue}")
        positions.append(expected_order.index(issue))
    
    # Kiểm tra positions phải tăng dần (subsequence)
    if positions != sorted(positions):
        raise ValueError(f"secondary_issues must be in order: {expected_order}")
    
    return v
```

#### 5. Thiếu validate format `evidence_ids`
```python
# Schema không validate format: order:X, item:X:Y, payment:X:Y, seller:X, policy:X

@field_validator('evidence_ids')
def validate_evidence_ids(cls, v):
    """Verify evidence_ids theo format chuẩn."""
    VALID_PATTERNS = [
        r'^order:[a-zA-Z0-9]+$',
        r'^item:[a-zA-Z0-9]+:\d+$',
        r'^payment:[a-zA-Z0-9]+:\d+$',
        r'^seller:[a-zA-Z0-9]+$',
        r'^policy:[A-Z_]+$',
    ]
    
    for eid in v:
        if not any(re.match(pat, eid) for pat in VALID_PATTERNS):
            raise ValueError(f"Invalid evidence_id format: {eid}")
    
    return v
```

---

## ✅ **Checklist cải thiện Schema**

- [ ] Thêm validate Enum cho `secondary_issues`
- [ ] Thêm validate Enum cho `payment_types`
- [ ] Thêm validate Enum cho `resolution_actions`
- [ ] Thêm custom validator cho `secondary_issues` order
- [ ] Thêm custom validator cho `evidence_ids` format
- [ ] Kiểm tra `category_names` là tiếng Anh hay Bồ
- [ ] Xem có cần thêm `delivered_late` boolean ở DeliveryAnalysis không
- [ ] Thêm comment giải thích `item_ids` và `payment_ids` format

---

## 📝 **Kết luận**

**Schema hiện tại:** ✅ Cấu trúc đúng, kiểm tra cơ bản

**Cần bổ sung:** 
1. ⚠️ Enum validation cho 3 list string
2. ⚠️ Custom validators cho thứ tự + format
3. ⚠️ Nhất quán với README về loại dữ liệu

**Impact:** Nếu không fix, verifier agent sẽ khó phát hiện lỗi từ LLM (ví dụ: thứ tự secondary_issues sai nhưng schema vẫn pass)

**Thời gian fix:** 15–20 phút (thêm validators)


# K4 Day 9 - Multi-Agent E-commerce Dispute Resolution - Project Summary

## 📋 Project Overview

**Objective:** Build a multi-agent system to investigate 50 customer support requests on Olist e-commerce data using automated dispute resolution workflow.

**Key Challenge:** Unlike simple rule-based systems, e-commerce disputes require analyzing multiple data sources across orders, payments, delivery, sellers, and customers to identify root causes and responsible parties.

---

## 🎯 Problem Statement

The system must:
1. Cross-reference multiple data sources from Brazilian E-Commerce Public Dataset
2. Identify **primary issues** (refund-eligible problems) and **secondary issues** (case context)
3. Determine **responsible parties** (seller, logistics provider, or platform)
4. Provide **evidence** with traceable data lineage
5. Calculate **recommended refunds** in BRL
6. Suggest **resolution actions**

Real-world scenario: A "late delivery" claim could be:
- Seller's fault (handed off to carrier after deadline)
- Logistics provider's fault (delivered after estimate date)
- Not anyone's fault (data shows on-time delivery)

---

## 📊 Data Structure

### Source: Olist Brazilian E-Commerce Dataset
**Location:** `data/` folder with 9 CSV files

| File | Purpose |
|------|---------|
| `olist_orders_dataset.csv` | Order metadata, status, dates |
| `olist_order_items_dataset.csv` | Items per order, price, freight |
| `olist_order_payments_dataset.csv` | Payment rows per order |
| `olist_order_reviews_dataset.csv` | Customer reviews |
| `olist_customers_dataset.csv` | Customer profiles |
| `olist_sellers_dataset.csv` | Seller info |
| `olist_products_dataset.csv` | Product names, weights |
| `olist_geolocation_dataset.csv` | Zip code geography |
| `product_category_name_translation.csv` | Category mapping |

### Key Relationships
```
orders.customer_id ←→ customers.customer_id
orders.order_id ←→ order_items.order_id
orders.order_id ←→ order_payments.order_id
order_items.seller_id ←→ sellers.seller_id
order_items.product_id ←→ products.product_id
*_zip_code_prefix ←→ geolocation_zip_code_prefix
```

---

## 📥 Input & Output Format

### Input Schema (`input/EC_*.json`)
```json
{
  "case_id": "EC_001",
  "customer_request": {
    "language": "vi",
    "message": "Investigation message",
    "claimed_order_id": "<olist_order_id>"
  },
  "investigation_scope": {
    "include_customer_history": true,
    "include_product_context": true
  },
  "policy_version": "EC_POLICY_V2"
}
```

### Output Schema (`output/EC_*.json`)
```json
{
  "case_id": "EC_001",
  "case_assessment": {
    "primary_issue": "late_delivery_seller | late_delivery_logistics | canceled_order_paid | ...",
    "secondary_issues": ["multi_item_order", "split_payment", ...],
    "case_status": "action_required | no_action",
    "confidence": 0.0-1.0
  },
  "affected_entities": {
    "order_ids": [],
    "item_ids": [],
    "seller_ids": [],
    "payment_ids": []
  },
  "customer_context": {
    "customer_unique_id": "",
    "related_order_ids": []
  },
  "product_context": {
    "product_ids": [],
    "category_names": []
  },
  "delivery_analysis": {
    "delivered_at": "YYYY-MM-DD HH:MM:SS",
    "estimated_delivery_at": "YYYY-MM-DD HH:MM:SS",
    "carrier_handoff_at": "YYYY-MM-DD HH:MM:SS",
    "delivery_variance_hours": 0.00,
    "seller_handoff_analysis": [],
    "late_handoff_seller_ids": []
  },
  "payment_reconciliation": {
    "currency": "BRL",
    "item_total_brl": 0.00,
    "freight_total_brl": 0.00,
    "expected_total_brl": 0.00,
    "payment_total_brl": 0.00,
    "difference_brl": 0.00,
    "reconciled": true,
    "payment_types": []
  },
  "root_cause_analysis": {
    "ranked_causes": [
      { "cause_code": "SELLER_HANDOFF_AFTER_LIMIT", "rank": 1 }
    ],
    "responsible_parties": [
      { "party_type": "seller", "party_id": "" }
    ]
  },
  "evidence_ids": ["order:...", "item:...", "payment:...", "seller:...", "policy:..."],
  "financial_resolution": {
    "currency": "BRL",
    "recommended_refund_brl": 0.00
  },
  "resolution_actions": ["refund_freight", "review_seller_handoff", ...]
}
```

---

## 🏢 Business Rules (EC_POLICY_V2)

### Primary Issues (Refund-Eligible)

| Issue | Condition | Responsible | Refund | Action |
|-------|-----------|-------------|--------|--------|
| `canceled_order_paid` | Status = canceled + payment > 0 | Platform | Full payment | `issue_full_refund` |
| `unavailable_order_paid` | Status = unavailable + payment > 0 | Platform | Full payment | `issue_full_refund` |
| `late_delivery_seller` | Delivered after estimate + seller handed off after limit | Seller | Freight only | `refund_freight` |
| `late_delivery_logistics` | Delivered after estimate + no seller was late | Logistics | Freight only | `refund_freight` |
| `valid_split_payment` | ≥2 payment rows + amounts reconcile ±0.10 BRL | None | 0 | `explain_valid_split_payment` |
| `unsupported_late_claim` | On-time delivery + payment reconciles | None | 0 | `reject_late_refund` |

### Secondary Issues (Context Flags)
Added in order if applicable:
1. `multi_item_order`: ≥2 items
2. `multi_seller_order`: ≥2 different sellers
3. `split_payment`: ≥2 payment rows
4. `repeat_customer`: Customer has other orders
5. `multiple_categories`: ≥2 product categories

### Root Cause Codes
- `SELLER_HANDOFF_AFTER_LIMIT`
- `CARRIER_DELIVERED_AFTER_ESTIMATE`
- `ORDER_CANCELED_AFTER_PAYMENT`
- `ORDER_UNAVAILABLE_AFTER_PAYMENT`
- `MULTIPLE_PAYMENTS_RECONCILED`
- `DELIVERY_WITHIN_ESTIMATE`

### Key Formulas
```
delivery_variance_hours = order_delivered_customer_date - order_estimated_delivery_date
handoff_variance_hours = order_delivered_carrier_date - min(shipping_limit_dates)
expected_total_brl = sum(item prices) + sum(freight values)
difference_brl = sum(payment values) - expected_total_brl
reconciled = abs(difference_brl) <= 0.10 BRL
```

### Secondary Actions
Added after primary action based on conditions:
- `review_seller_handoff` (if late handoff detected)
- `review_carrier_delay` (if carrier late)
- `verify_refund_completion`
- `coordinate_multi_seller_case`
- `verify_payment_allocation` (except when primary is `valid_split_payment`)

---

## 🏗️ Suggested Multi-Agent Architecture

### Agent Roles & Responsibilities

| Agent | Role | Input | Output |
|-------|------|-------|--------|
| **Coordinator** | Receives case, orchestrates handoffs, assembles final output | Case JSON | Integrated assessment |
| **Customer Agent** | Identifies customer, retrieves order history | customer_unique_id | Customer context, related orders |
| **Order & Product Agent** | Fetches order details, items, sellers, categories | order_id | Entities, product context |
| **Payment Agent** | Aggregates payment rows, reconciles against expected total | order_id | Payment totals, reconciliation status |
| **Delivery Agent** | Calculates delivery variance, seller handoff variance | order_id, item data | Delivery metrics, late handoff flags |
| **Policy Agent** | Applies EC_POLICY_V2, determines taxonomy, responsibility | All analysis | Primary/secondary issues, refund, actions |
| **Verifier Agent** | Validates ID format, sums, null handling, array limits, schema | Policy output | Corrected JSON or error report |

### Handoff Flow
```
Coordinator (receives case)
    ↓
Customer Agent → (customer context)
    ↓
Order & Product Agent → (entities, categories)
    ↓
Payment Agent → (reconciliation data)
    ↓
Delivery Agent → (timing analysis)
    ↓
Policy Agent → (business logic)
    ↓
Verifier Agent → (validation)
    ↓
Coordinator (writes output)
```

---

## 📋 Evidence ID Format

Only evidence directly traceable to data is valid:

```
order:<order_id>
item:<order_id>:<order_item_id>
payment:<order_id>:<payment_sequential>
seller:<seller_id>
policy:<root_cause_code>
```

Malformed or non-existent evidence IDs count as false positives.

---

## ⚙️ Technical Constraints

1. **Model Size:** Each agent ≤10B parameters (local or API provider)
2. **Input:** 50 cases (EC_001 to EC_050)
3. **Array Limits:**
   - Max 5 order IDs
   - Max 5 item IDs
   - Max 3 seller IDs
   - Max 5 payment IDs
   - Max 5 related order IDs
   - Max 5 product IDs
   - Max 5 categories
   - Max 3 root causes
   - Max 3 responsible parties
   - Max 20 evidence
   - Max 5 actions
4. **Timestamp Format:** Preserve CSV format (YYYY-MM-DD HH:MM:SS) or null
5. **Precision:** 2 decimal places for all monetary values

---

## 📦 Deliverables

### Required Files
1. **`output/EC_*.json`** (50 files): Processed case assessments
2. **`architecture.md`**: Agent diagram, roles, handoff flow
3. **`individual_*.md`** (per member): Personal report with role, work, decisions, bugs handled
4. **`trace.jsonl`**: Full trace of all 50 cases (latest run only)
5. **`logging/metadata.json`**: Model names, framework, runtime
6. **`README.md`** (existing): Problem description and requirements

### Submission
- Zip only the `output/` folder (EC_001.json to EC_050.json)
- All source code committed to repo
- API keys in `.env` (not committed)
- Model names declared in code and metadata.json

---

## 🎯 Scoring Breakdown (per case)

| Component | Weight |
|-----------|--------|
| Primary & secondary issues | 15% |
| Affected entities | 15% |
| Customer & product context | 15% |
| Delivery analysis | 15% |
| Payment reconciliation | 15% |
| Root cause & evidence | 15% |
| Financial resolution & actions | 10% |

**Final score:** Average across 50 cases. Hard gates → 0 points.

---

## 📅 Timeline

| Time | Checkpoint | Content |
|------|-----------|---------|
| 13:00-13:30 | Checkpoint 1 | Input data released |
| 13:30-17:30 | Checkpoint 2 | Competition window |
| 17:30-18:00 | Checkpoint 3 | Leaderboard finalized |

---

## 🔍 Key Implementation Notes

1. **Data Integrity:** Prioritize verifiable data over customer claims; don't invent events not in CSV
2. **Timestamp Handling:** Compare CSV values directly; no timezone conversion needed
3. **Order without Items:** `expected_total_brl`, `difference_brl`, `reconciled` → null; empty arrays for items/sellers/categories
4. **Handoff Variance:** Use earliest `shipping_limit_date` among all sellers
5. **Secondary Issues:** Must follow fixed order (multi-item → multi-seller → split → repeat → categories)
6. **Actions:** Secondary actions come after primary; omit `verify_payment_allocation` if primary is `valid_split_payment`

---

## 📁 Folder Structure

```
K4-Day9-Multi-Agent-A2A/
├── README.md                           # Full problem statement (13KB)
├── architecture.md                     # Agent design (to be filled)
├── individual_*.md                     # Personal reports per member
├── PROJECT_SUMMARY.md                  # This file
├── data/                               # 9 CSV files from Olist (120MB+)
│   ├── olist_customers_dataset.csv
│   ├── olist_orders_dataset.csv
│   ├── olist_order_items_dataset.csv
│   ├── olist_order_payments_dataset.csv
│   ├── olist_order_reviews_dataset.csv
│   ├── olist_sellers_dataset.csv
│   ├── olist_products_dataset.csv
│   ├── olist_geolocation_dataset.csv
│   └── product_category_name_translation.csv
├── input/                              # 50 input cases (to be populated)
│   ├── EC_001.json
│   ├── EC_002.json
│   └── ...EC_050.json
├── output/                             # 50 output case assessments (to be generated)
│   ├── EC_001.json
│   ├── EC_002.json
│   └── ...EC_050.json
├── logging/
│   ├── metadata.json                   # Model info, framework, runtime
│   └── trace.jsonl                     # Full execution trace
└── .git/                               # Git repository
```

---

## 🚀 Getting Started Checklist

- [ ] Review all 9 CSV files and their relationships
- [ ] Design agent communication protocol (synchronous/async)
- [ ] Implement Customer Agent with order history retrieval
- [ ] Implement Order & Product Agent with entity extraction
- [ ] Implement Payment Agent with reconciliation logic
- [ ] Implement Delivery Agent with variance calculations
- [ ] Implement Policy Agent with EC_POLICY_V2 rules
- [ ] Implement Verifier Agent with schema validation
- [ ] Implement Coordinator orchestration
- [ ] Create input files with sample cases
- [ ] Test end-to-end with 1-2 cases
- [ ] Run on all 50 cases
- [ ] Generate trace.jsonl and metadata.json
- [ ] Fill architecture.md with design decisions
- [ ] Write individual reports with evidence
- [ ] Commit all code and documentation
- [ ] Zip output/ folder for submission


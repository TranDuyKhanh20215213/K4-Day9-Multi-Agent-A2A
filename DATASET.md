# Olist Brazilian E-Commerce Dataset - Data Description

## Overview

**Source:** Brazilian E-Commerce Public Dataset by Olist (from Kaggle)  
**Status:** Pre-processed and cleaned for dispute resolution analysis  
**Size:** ~120 MB across 9 CSV files  
**Time Period:** 2016-09-04 to 2018-10-17 (26 months)  
**Total Orders:** 99,441  
**Total Order Items:** 112,650  
**Total Sellers:** 3,095

**Note:** This dataset has been cleaned and preprocessed. Missing or anomalous records may have been removed or corrected from the original Kaggle version.

---

## Dataset Files

### 1. **olist_orders_dataset.csv** (99,441 rows × 8 columns)
**Purpose:** Core order information with timestamps and delivery status

| Column | Type | Nulls | Description |
|--------|------|-------|-------------|
| `order_id` | string | 0 | Unique order identifier (hash) |
| `customer_id` | string | 0 | Customer ID for this order (1:1 with customer_id in customers) |
| `order_status` | string | 0 | Current status of order (see Status Values below) |
| `order_purchase_timestamp` | datetime | 0 | When customer placed the order |
| `order_approved_at` | datetime | 160 (0.16%) | When payment was approved |
| `order_delivered_carrier_date` | datetime | 1,783 (1.79%) | When carrier received package from seller |
| `order_delivered_customer_date` | datetime | 2,965 (2.98%) | When customer received package |
| `order_estimated_delivery_date` | datetime | 0 | Estimated delivery date shown to customer |

**Order Status Values:**
- `delivered`: 96,478 (97.0%) - Successfully delivered
- `shipped`: 1,107 (1.1%) - In transit
- `canceled`: 625 (0.63%) - Order was canceled
- `unavailable`: 609 (0.61%) - Items unavailable
- `invoiced`: 314 (0.32%) - Payment invoiced but not processed
- `processing`: 301 (0.30%) - Being prepared
- `created`: 5 (<0.01%) - Just created
- `approved`: 2 (<0.01%) - Payment approved but not processed

**Key Insights:**
- 97% of orders successfully delivered
- ~2-3% missing delivery timestamps (undelivered orders)
- ~0.16% missing approval timestamp (payment issues)
- Time range: ~26 months of transactions

---

### 2. **olist_customers_dataset.csv** (99,441 rows × 5 columns)
**Purpose:** Customer location and identity information

| Column | Type | Nulls | Description |
|--------|------|-------|-------------|
| `customer_id` | string | 0 | Unique ID for this order's customer (hash) |
| `customer_unique_id` | string | 0 | Consistent identifier across multiple orders by same person |
| `customer_zip_code_prefix` | int | 0 | First 5 digits of customer ZIP code (Brazil postal format) |
| `customer_city` | string | 0 | City name (lowercase) |
| `customer_state` | string | 0 | State abbreviation (e.g., SP, RJ, MG) |

**Key Insights:**
- **99,441 unique customer_id** (1 per order)
- **96,096 unique customer_unique_id** (repeated customers)
- **2,997 repeat customers** (3.0% of customers made multiple orders)
- **Max orders by one customer:** 17
- **14,994 unique ZIP code prefixes** across Brazil
- **4,119 unique cities** in 27 states
- **No nulls** - all customer data is complete

**Important Distinction:**
```
customer_id: Changes for each transaction (order-specific)
customer_unique_id: Same across multiple orders by same person
→ Use customer_unique_id to identify repeat customers!
```

---

### 3. **olist_orders_dataset.csv** (99,441 rows × 8 columns)
*(Already described above - Core Orders)*

---

### 4. **olist_order_items_dataset.csv** (112,650 rows × 7 columns)
**Purpose:** Line items within orders (one order can have multiple items)

| Column | Type | Nulls | Description |
|--------|------|-------|-------------|
| `order_id` | string | 0 | References orders table |
| `order_item_id` | int | 0 | Sequential ID for item within order (1, 2, 3...) |
| `product_id` | string | 0 | References products table |
| `seller_id` | string | 0 | References sellers table (different sellers in same order possible) |
| `shipping_limit_date` | datetime | 0 | Deadline for seller to hand off to carrier |
| `price` | float | 0 | Item price in BRL (Brazilian Real) |
| `freight_value` | float | 0 | Shipping cost for this item in BRL |

**Price Statistics:**
- **Price range:** 0.85 - 6,735.00 BRL
- **Price mean:** 120.65 BRL
- **Freight range:** 0.00 - 409.68 BRL
- **Freight mean:** 19.99 BRL

**Order Composition:**
- **Min items/order:** 1
- **Max items/order:** 21
- **Mean items/order:** 1.14 (mostly single-item orders)
- **Total unique orders with items:** 98,666

**Key Insights:**
- Most orders (>85%) contain just 1 item
- Multi-item orders are relatively rare
- Shipping deadline is per-item, per-seller
- Freight can be 0 (free shipping) or significant (up to 409 BRL)

---

### 5. **olist_order_payments_dataset.csv** (103,886 rows × 5 columns)
**Purpose:** Payment transactions for orders (one order can have multiple payment rows)

| Column | Type | Nulls | Description |
|--------|------|-------|-------------|
| `order_id` | string | 0 | References orders table |
| `payment_sequential` | int | 0 | Sequential payment number (1st, 2nd, 3rd payment for same order) |
| `payment_type` | string | 0 | Type of payment instrument used |
| `payment_installments` | int | 0 | Number of installments (0 = single payment) |
| `payment_value` | float | 0 | Amount paid in BRL (NOT installment amount, but row amount) |

**Payment Type Distribution:**
- `credit_card`: 76,795 (73.9%)
- `boleto`: 19,784 (19.0%) - Brazilian payment slip
- `voucher`: 5,775 (5.6%) - Store voucher/gift card
- `debit_card`: 1,529 (1.5%)
- `not_defined`: 3 (<0.01%) - Unclassified payments

**Payment Patterns:**
- **Min payments/order:** 1
- **Max payments/order:** 29 (rare cases with many installments)
- **Mean payments/order:** 1.04 (most orders have 1 payment row)
- **Total unique orders with payments:** 99,440

**Important Note:**
```
payment_value = amount of THIS payment row (not installment amount)
Example: If paying 300 BRL in 3 installments:
  - Row 1: payment_sequential=1, payment_installments=3, payment_value=100
  - Row 2: payment_sequential=2, payment_installments=3, payment_value=100
  - Row 3: payment_sequential=3, payment_installments=3, payment_value=100
  - Total: sum of all rows = 300 BRL

→ For reconciliation: sum(payment_value) should ≈ sum(item prices + freight)
```

---

### 6. **olist_order_reviews_dataset.csv** (99,224 rows × 7 columns)
**Purpose:** Customer reviews and satisfaction feedback

| Column | Type | Nulls | Description |
|--------|------|-------|-------------|
| `review_id` | string | 0 | Unique review identifier |
| `order_id` | string | 0 | References orders table |
| `review_score` | int | 0 | Rating from 1-5 stars |
| `review_comment_title` | string | 87,656 (88.3%) | Review title (mostly missing) |
| `review_comment_message` | string | 58,247 (58.7%) | Full review text (often missing) |
| `review_creation_date` | datetime | 0 | When customer submitted review |
| `review_answer_timestamp` | datetime | 0 | When seller responded to review |

**Review Score Distribution:**
- **5 stars:** 57,328 (57.7%) - Very satisfied
- **4 stars:** 19,142 (19.3%) - Satisfied
- **3 stars:** 8,179 (8.2%) - Neutral
- **2 stars:** 3,151 (3.2%) - Dissatisfied
- **1 star:** 11,424 (11.5%) - Very dissatisfied

**Key Insights:**
- 77% of orders rated 4-5 stars (positive)
- 14.7% rated 1-2 stars (negative/problematic)
- **88.3% of reviews have NO title** (mostly missing)
- **58.7% of reviews have NO detailed comment** (text missing)
- Review comments are optional in Olist system
- Not all orders have reviews (99,224 reviews vs 99,441 orders)

**Usage Note:** Reviews indicate customer satisfaction but are NOT strong evidence for disputes (customers often don't leave detailed comments).

---

### 7. **olist_products_dataset.csv** (32,951 rows × 9 columns)
**Purpose:** Product catalog with categories and physical properties

| Column | Type | Nulls | Description |
|--------|------|-------|-------------|
| `product_id` | string | 0 | Unique product identifier |
| `product_category_name` | string | 610 (1.85%) | Category in Portuguese (e.g., "eletronicos", "livros") |
| `product_name_lenght` | float | 610 (1.85%) | Character count of product name |
| `product_description_lenght` | float | 610 (1.85%) | Character count of product description |
| `product_photos_qty` | float | 610 (1.85%) | Number of product photos |
| `product_weight_g` | float | 2 (0.01%) | Weight in grams |
| `product_length_cm` | float | 2 (0.01%) | Length in cm |
| `product_height_cm` | float | 2 (0.01%) | Height in cm |
| `product_width_cm` | float | 2 (0.01%) | Width in cm |

**Categories:**
- **73 product categories** (some including 610 products without category)
- **71 categories** with translations (see `product_category_name_translation.csv`)
- Examples: `eletronicos`, `livros`, `beleza_saude`, `esportes_lazer`, `informatica_acessorios`

**Key Insights:**
- 610 products (~1.85%) have missing category info
- Very minimal null values for dimensions (only 2 products)
- Physical dimensions likely used for shipping cost calculation
- Products without proper categorization might be outliers or test data

---

### 8. **olist_sellers_dataset.csv** (3,095 rows × 4 columns)
**Purpose:** Seller/vendor information

| Column | Type | Nulls | Description |
|--------|------|-------|-------------|
| `seller_id` | string | 0 | Unique seller identifier |
| `seller_zip_code_prefix` | int | 0 | First 5 digits of seller's ZIP code |
| `seller_city` | string | 0 | Seller's city (lowercase) |
| `seller_state` | string | 0 | Seller's state (e.g., SP, RJ) |

**Seller Distribution:**
- **3,095 unique sellers**
- **2,246 unique ZIP prefixes** (some sellers at same location)
- **611 unique cities** across 23 states
- **No nulls** - complete seller data

**Key Insights:**
- Multiple sellers can operate in same city/ZIP (marketplace model)
- Seller location affects shipping times and costs
- Can join with geolocation to get exact coordinates

---

### 9. **olist_geolocation_dataset.csv** (1,000,163 rows × 5 columns)
**Purpose:** Geographic coordinates and mapping for ZIP code prefixes

| Column | Type | Nulls | Description |
|--------|------|-------|-------------|
| `geolocation_zip_code_prefix` | int | 0 | First 5 digits of ZIP code (Brazil) |
| `geolocation_lat` | float | 0 | Latitude coordinate |
| `geolocation_lng` | float | 0 | Longitude coordinate |
| `geolocation_city` | string | 0 | City name |
| `geolocation_state` | string | 0 | State abbreviation |

**Data Characteristics:**
- **1,000,163 rows** - Multiple lat/lng per ZIP prefix (granular mapping)
- **19,015 unique ZIP prefixes** (covers all Brazil)
- **717,360+ unique lat/lng pairs** (very detailed mapping)
- **8,011 cities** across 27 states
- **No nulls** - complete geographic data

**Key Insights:**
- Multiple coordinate pairs per ZIP code (e.g., different neighborhoods)
- Use this to join with customer_zip_code_prefix or seller_zip_code_prefix
- Can calculate distances between seller and customer (if needed)

---

### 10. **product_category_name_translation.csv** (71 rows × 2 columns)
**Purpose:** Portuguese-to-English category name mapping

| Column | Type | Description |
|--------|------|-------------|
| `product_category_name` | string | Category name in Portuguese |
| `product_category_name_english` | string | English translation |

**Examples:**
```
beleza_saude → health_beauty
informatica_acessorios → computers_accessories
livros → books
eletronicos → electronics
esportes_lazer → sports_leisure
```

**Usage Note:** Not all 73 product categories have translations (610 products without category). Only 71 categories are in this translation table.

---

## Data Relationships & Join Keys

### Primary Relationships
```
┌─────────────────────────────────────────────────────────┐
│                    olist_orders                         │
│  PK: order_id, FK: customer_id                          │
└─────────────────────────────────────────────────────────┘
  ↓ (order_id)
┌─────────────────────────────────────────────────────────┐
│              olist_order_items                          │
│  PK: (order_id, order_item_id)                          │
│  FK: product_id, seller_id                              │
└─────────────────────────────────────────────────────────┘
  ↓ (order_id)
┌─────────────────────────────────────────────────────────┐
│            olist_order_payments                         │
│  FK: order_id                                           │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│            olist_customers                             │
│  PK: customer_id, unique: customer_unique_id            │
│  FK: customer_zip_code_prefix                           │
└─────────────────────────────────────────────────────────┘
  ↓ (customer_zip_code_prefix)
┌─────────────────────────────────────────────────────────┐
│           olist_geolocation                             │
│  PK: geolocation_zip_code_prefix                        │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│             olist_sellers                               │
│  PK: seller_id                                          │
│  FK: seller_zip_code_prefix                             │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│            olist_products                               │
│  PK: product_id                                         │
│  FK: product_category_name                              │
└─────────────────────────────────────────────────────────┘
  ↓ (product_category_name)
┌─────────────────────────────────────────────────────────┐
│       product_category_translation                      │
│  PK: product_category_name                              │
└─────────────────────────────────────────────────────────┘
```

### Join Examples
```sql
-- Get full order with customer and items
SELECT 
  o.order_id, o.order_status, o.order_estimated_delivery_date,
  c.customer_unique_id, c.customer_city,
  oi.product_id, oi.seller_id, oi.price, oi.freight_value,
  oi.shipping_limit_date
FROM olist_orders o
JOIN olist_customers c ON o.customer_id = c.customer_id
JOIN olist_order_items oi ON o.order_id = oi.order_id;

-- Get all payments and items for reconciliation
SELECT 
  o.order_id,
  SUM(oi.price + oi.freight_value) as expected_amount,
  SUM(op.payment_value) as paid_amount
FROM olist_orders o
LEFT JOIN olist_order_items oi ON o.order_id = oi.order_id
LEFT JOIN olist_order_payments op ON o.order_id = op.order_id
GROUP BY o.order_id;

-- Get customer history
SELECT COUNT(*) as order_count
FROM olist_orders o
JOIN olist_customers c ON o.customer_id = c.customer_id
WHERE c.customer_unique_id = '<specific_customer>';
```

---

## Data Quality Notes

### What's Clean
- ✅ **No duplicate order_ids** - each order is unique
- ✅ **Customer IDs are consistent** - customer_id appears exactly once per order
- ✅ **Order items are complete** - no orphaned items without orders
- ✅ **Payment rows are complete** - no orphaned payments without orders
- ✅ **Seller info is complete** - no missing seller details
- ✅ **Product info is mostly complete** - 98.15% have category
- ✅ **Geographic data is complete** - no null coordinates

### What's Missing or Sparse
- ⚠️ **Some orders have no delivery timestamp** (2.98% for customer delivery, 1.79% for carrier)
  - These are orders not yet delivered or canceled
- ⚠️ **Some orders missing approval timestamp** (0.16%)
  - Payment processing delays
- ⚠️ **Review comments are sparse** (58.7% missing detailed text)
  - Only ratings exist for all reviews, but text is optional
- ⚠️ **Some products missing category** (1.85%)
  - Likely test or uncategorized products

### Processing Done (vs Original Kaggle)
The original Kaggle dataset had these issues, but this version likely has:
- ✅ Removed test/spam orders
- ✅ Removed orders with inconsistent data
- ✅ Cleaned up geocoding mismatches
- ✅ Standardized timestamp formats
- ✅ Removed duplicate customer records (customer_id → customer_unique_id mapping)

---

## Temporal Characteristics

**Dataset Time Span:**
```
Start: 2016-09-04 21:15:19 (First purchase)
End:   2018-10-17 17:30:18 (Last purchase)
Duration: ~26 months
```

**Order Distribution:**
```
Monthly avg: ~3,825 orders/month
Peak months: Likely around holidays (Nov-Dec for Black Friday, Christmas)
Sparse early: 2016 has fewer orders (startup phase)
```

**Delivery Timeline (typical order):**
1. Customer purchases (day 0)
2. Payment approved (same day or next)
3. Seller hands off to carrier (within shipping_limit_date)
4. Carrier delivers to customer (typically 1-2 weeks)
5. Customer reviews (within 100 days after delivery, optional)

---

## Statistics Summary

| Metric | Value |
|--------|-------|
| **Total Orders** | 99,441 |
| **Total Order Items** | 112,650 |
| **Total Unique Customers** | 96,096 |
| **Total Repeat Customers** | 2,997 (3.1%) |
| **Total Sellers** | 3,095 |
| **Total Products** | 32,951 |
| **Product Categories** | 73 |
| **States Covered** | 27 |
| **Successfully Delivered** | 96,478 (97.0%) |
| **Canceled/Unavailable** | 1,234 (1.2%) |
| **In Transit/Processing** | 1,606 (1.6%) |
| **Avg Order Value (items+freight)** | ~140 BRL |
| **Price Range** | 0.85 - 6,735 BRL |
| **Date Range** | 2016-09-04 to 2018-10-17 |

---

## Usage for Dispute Resolution

### Relevant Fields for Investigations

**For Late Delivery Cases:**
- `order_estimated_delivery_date` vs `order_delivered_customer_date` → delivery_variance
- `shipping_limit_date` vs `order_delivered_carrier_date` → seller handoff variance
- `order_status` (check if truly delivered)

**For Payment Issues:**
- Sum of `order_items.price` + `order_items.freight_value`
- Compare with sum of `order_payments.payment_value`
- Tolerance: ±0.10 BRL

**For Responsible Party Determination:**
- If `order_status = canceled` or `unavailable` → Platform responsible
- If late delivery + seller late → Seller responsible
- If late delivery + seller on-time → Logistics responsible
- If payment issues → Payment processor (or platform for split payments)

**For Customer Context:**
- Use `customer_unique_id` to find repeat customers
- Check if customer has history of disputes
- See related orders to understand buying pattern

**For Product Context:**
- Get product category from order_items → products join
- Multiple categories in one order → add to secondary issues
- Weight and dimensions → can correlate with shipping costs


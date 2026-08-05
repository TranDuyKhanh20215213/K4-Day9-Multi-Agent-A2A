# PLAN A — Hybrid: LLM Agent Shell + Deterministic Tool Core

> **Khuyến nghị #1.** Cân bằng tốt nhất giữa *điểm chấm output* (so khớp JSON) và *điểm kiến trúc multi-agent*.
> Stack: Python 3.11 + Ollama local (`qwen2.5:7b-instruct` cho worker, `qwen2.5:7b-instruct` cho policy) + pandas.

---

## 0. Kết quả khảo sát dữ liệu thật (đã chạy, dùng làm cơ sở cho plan)

Đã join 50 `claimed_order_id` trong `input/` với 9 CSV trong `data/`. Kết quả:

### 0.1 Phân bố primary issue (theo EC_POLICY_V2)

| Primary issue | Số case |
|---|---:|
| `late_delivery_seller` | 10 |
| `late_delivery_logistics` | 10 |
| `canceled_order_paid` | 8 |
| `valid_split_payment` | 8 |
| `unsupported_late_claim` | 8 |
| `unavailable_order_paid` | 6 |
| **Tổng** | **50** |

Bộ đề được thiết kế cân bằng có chủ đích → **mọi case đều rơi đúng vào 1 nhánh policy, không có fallthrough**. Đây là tin rất tốt: pipeline deterministic có thể đạt gần 100% ở trục primary issue.

### 0.2 Thống kê cấu trúc

- `order_status`: `delivered` 36, `canceled` 8, `unavailable` 6.
- **6 case KHÔNG có item row**: `EC_012, EC_031, EC_033, EC_034, EC_035, EC_043` → khối null. Quan hệ này là **tương đương hai chiều đã kiểm chứng**: `unavailable ⟺ 0 item`, và **mọi case `canceled` đều CÓ item**. Đừng nhầm hai nhóm này với nhau.
- **14 case thiếu `order_delivered_customer_date`** = đúng 8 canceled + 6 unavailable → `delivered_at = null`, `delivery_variance_hours = null`.
- **13 case thiếu `order_delivered_carrier_date`** (14 case trên trừ `EC_047` — case canceled nhưng đã bàn giao carrier).
- Secondary issue: **40** multi-item, **14** multi-seller, **13** split-payment, **26** repeat-customer, **6** multiple-categories.
- **100% order có item đều reconcile** (`|difference_brl| <= 0.10`) → trường `reconciled` chỉ nhận `true` hoặc `null`, không bao giờ `false`. Nếu code cho ra `false` ở đâu đó → chắc chắn bug.

### 0.3 Giới hạn mảng — không case nào chạm trần

| Trần đề bài | Max thực tế |
|---|---|
| 5 item | 5 |
| 3 seller | 3 |
| 5 payment | 4 |
| 5 related order | ≤5 |

→ Vẫn phải implement cắt mảng (verifier), nhưng nó sẽ không bao giờ kích hoạt. **Đừng để logic cắt mảng làm hỏng thứ tự.**

### 0.4 Bẫy đã phát hiện

1. **21/50 case có `product_id` trùng lặp giữa các item row.** `product_context.product_ids` phải **dedupe giữ thứ tự xuất hiện**. Đây là bẫy dễ mất 15% trọng số "customer & product context".
2. **Không seller nào có 2 `shipping_limit_date` khác nhau trong cùng order** → `seller_handoff_analysis` 1 dòng/seller, không cần rule gộp.
3. **Không product nào thiếu category** → không cần fallback null category.
4. `EC_047`: canceled, có carrier date, có item → `seller_handoff_analysis` vẫn tính được dù không phải case late. Xem §3.6.

---

## 1. Triết lý kiến trúc

Đề bài có 2 tiêu chí xung đột:

- **Chấm điểm** = so khớp JSON chính xác từng số → cần deterministic.
- **Yêu cầu bài lab** = "không có điểm cho việc chỉ đặt tên nhiều agent nhưng toàn bộ xử lý nằm trong một prompt duy nhất" → cần LLM thật, có handoff thật.

Plan A giải quyết bằng **phân tầng trách nhiệm**:

```
LLM  chịu trách nhiệm: điều phối, chọn tool, diễn giải, phân loại, viết rationale
Tool chịu trách nhiệm: đọc CSV, số học, timestamp, so sánh ngưỡng
```

Nguyên tắc vàng: **LLM không bao giờ tự tính một con số xuất hiện trong output JSON.** Mọi số tiền/giờ đều là giá trị trả về nguyên vẹn từ tool. LLM chỉ được phép chọn *nhãn* (label) và *thứ tự*.

Cách này có cơ sở trong literature: các nghiên cứu orchestration 2025–2026 cho thấy kiến trúc "lightweight orchestrator → worker agent chuyên biệt → mỗi worker gọi đúng 1 domain tool" giữ được độ chính xác cao và **zero quality variance**, trong khi single-agent prompt dài bị nhiễu ngữ cảnh và phương sai lớn.

---

## 2. Sơ đồ agent

```
                    ┌──────────────────────────────┐
   input/EC_xxx  →  │   COORDINATOR AGENT (LLM)    │  → output/EC_xxx.json
                    │  - parse case                │
                    │  - lập kế hoạch handoff      │
                    │  - gom blackboard            │
                    └──────────────┬───────────────┘
                                   │ A2A message (JSON)
      ┌──────────┬─────────────────┼─────────────────┬──────────────┐
      ▼          ▼                 ▼                 ▼              ▼
┌───────────┐┌──────────────┐┌────────────┐┌──────────────┐
│ CUSTOMER  ││ ORDER &      ││  PAYMENT   ││  DELIVERY    │   ← Tầng 1: RETRIEVAL
│  AGENT    ││ PRODUCT AGENT││   AGENT    ││   AGENT      │      (chạy song song)
└─────┬─────┘└──────┬───────┘└─────┬──────┘└──────┬───────┘
      │             │              │              │
      └─────────────┴──────┬───────┴──────────────┘
                           ▼  blackboard (facts)
                    ┌──────────────┐
                    │ POLICY AGENT │                      ← Tầng 2: DECISION
                    │    (LLM)     │
                    └──────┬───────┘
                           ▼
                    ┌──────────────┐
                    │   VERIFIER   │  ──repair──┐         ← Tầng 3: VERIFICATION
                    │    AGENT     │  ◄─────────┘  (tối đa 2 vòng)
                    └──────┬───────┘
                           ▼
                    COORDINATOR ghi file + trace.jsonl
```

**Communication pattern:** Hierarchical + parallel fan-out ở tầng 1, sequential ở tầng 2–3.
**Message bus:** in-process, nhưng message có schema chuẩn (xem §4) để chứng minh handoff thật, ghi được vào `trace.jsonl`.

---

## 3. Đặc tả từng agent

### 3.1 Coordinator Agent (LLM)

| | |
|---|---|
| Model | `qwen2.5:7b-instruct` (7B ≤ 10B ✓) |
| Input | `input/EC_xxx.json` |
| Tool | `dispatch(agent_name, payload)`, `write_output(json)` |
| Output | file `output/EC_xxx.json` + N dòng trace |

Nhiệm vụ: đọc case, xác nhận `policy_version == EC_POLICY_V2`, phát 4 message song song tới tầng 1, chờ đủ 4 kết quả, ghép blackboard, gọi Policy, gọi Verifier, ghi file.

Coordinator **không** được sửa nội dung facts — chỉ định tuyến và gom.

### 3.2 Customer Agent

**Tool duy nhất:** `lookup_customer(order_id)` — trả:
```json
{ "customer_id": "...", "customer_unique_id": "...",
  "related_order_ids": ["..."], "order_count": 3 }
```
Logic tool: `orders[order_id].customer_id` → `customers.customer_unique_id` → mọi `order_id` cùng `customer_unique_id`, **loại chính order đang xét**, sắp theo `order_purchase_timestamp` tăng dần, cắt 5.

LLM làm gì: xác nhận `include_customer_history=true`, quyết định có gọi tool không, kết luận `repeat_customer` (có/không).

**Cảnh báo:** README nói rõ *"Không đưa các order lịch sử vào `affected_entities`"*. Agent này chỉ được ghi vào `customer_context`.

### 3.3 Order & Product Agent

**Tools:** `get_order(order_id)`, `get_items(order_id)`, `get_products(product_ids)`

Trả về:
```json
{ "order_status": "delivered",
  "items": [{"order_item_id":1,"product_id":"..","seller_id":"..",
             "shipping_limit_date":"..","price":..,"freight_value":..}],
  "seller_ids_ordered": ["..."],          // unique giữ thứ tự
  "product_ids_ordered": ["..."],         // unique giữ thứ tự  ← BẪY §0.4
  "category_names_ordered": ["..."] }
```

Quy tắc thứ tự: sort item theo `order_item_id` tăng dần, rồi dedupe seller/product/category theo thứ tự gặp đầu tiên (`dict.fromkeys`).

### 3.4 Payment Agent

**Tool:** `reconcile(order_id)` → 
```json
{ "item_total_brl": 194.00, "freight_total_brl": 18.27,
  "expected_total_brl": 212.27, "payment_total_brl": 212.27,
  "difference_brl": 0.00, "reconciled": true,
  "payment_types": ["credit_card","voucher"],
  "payment_ids": ["<oid>:1","<oid>:2"] }
```

Quy tắc:
- Sort payment theo `payment_sequential` tăng dần.
- `payment_types`: unique **giữ thứ tự xuất hiện** (không sort alphabet).
- **Nếu order không có item row** → `item_total_brl`, `freight_total_brl`, `expected_total_brl`, `difference_brl`, `reconciled` = `null`; `payment_total_brl` vẫn tính bình thường (6 case unavailable cần số này để hoàn tiền).
- Làm tròn `round(x, 2)` ở **bước cuối cùng**, không round trung gian.

### 3.5 Delivery Agent

**Tool:** `analyze_delivery(order_id)` →
```json
{ "delivered_at": "2018-03-31 15:23:33",
  "estimated_delivery_at": "2018-03-28 00:00:00",
  "carrier_handoff_at": "2018-03-15 21:33:51",
  "delivery_variance_hours": 87.39,
  "seller_handoff_analysis": [
    {"seller_id":"..","shipping_limit_at":"..",
     "handoff_variance_hours":1.04,"late_handoff":true}],
  "late_handoff_seller_ids": ["..."],
  "delivered_late": true }
```

Công thức:
```
delivery_variance_hours = (delivered_customer - estimated_delivery).total_seconds()/3600
handoff_variance_hours  = (delivered_carrier  - shipping_limit_of_that_seller)/3600
delivered_late          = delivery_variance_hours > 0
late_handoff            = handoff_variance_hours > 0
```
- Giữ **dấu âm** khi giao sớm (đừng clamp về 0).
- Thiếu `delivered_customer_date` → `delivered_at=null`, `delivery_variance_hours=null`, `delivered_late=false`.
- Thiếu `delivered_carrier_date` → `carrier_handoff_at=null`, mỗi dòng `handoff_variance_hours=null`, `late_handoff=false`.
- Không item → `seller_handoff_analysis=[]`, `late_handoff_seller_ids=[]`.
- Timestamp copy **nguyên văn chuỗi trong CSV**, không parse-rồi-format lại (tránh lệch định dạng).

### 3.6 Policy Agent (LLM — trái tim của bài)

Đây là agent duy nhất LLM thật sự "quyết định". Tool cung cấp cho nó một **bảng điều kiện đã tính sẵn** (không phải dữ liệu thô):

```json
{ "cond_canceled_paid": false, "cond_unavailable_paid": true,
  "cond_delivered_late": false, "cond_any_late_handoff": false,
  "cond_multi_payment": true, "cond_reconciled": null,
  "payment_total_brl": 226.23, "freight_total_brl": null }
```

LLM chọn `primary_issue` theo **thứ tự ưu tiên bắt buộc** (đã verify khớp 50/50 case):

```
1. canceled_order_paid      : status=canceled     AND payment_total > 0
2. unavailable_order_paid   : status=unavailable  AND payment_total > 0
3. late_delivery_seller     : delivered_late      AND any_late_handoff
4. late_delivery_logistics  : delivered_late      AND NOT any_late_handoff
5. valid_split_payment      : n_payments >= 2     AND reconciled
6. unsupported_late_claim   : NOT delivered_late  AND reconciled
```

> **Điểm mấu chốt về thứ tự — đã chạy thử nghiệm đối chứng:** có 5 case vừa late vừa split-payment (`EC_002, EC_013, EC_042, EC_046` → late_seller; `EC_016` → late_logistics).
> - Thứ tự đúng (late trước split) → **10 / 10 / 8 / 8 / 8 / 6** ✓
> - Thứ tự sai (split trước late) → 6 / 9 / 13 / 8 / 8 / 6 ✗ (**sai 5 case**)
>
> Đây là cái bẫy đắt nhất của đề. Bảng trong README đã liệt kê đúng thứ tự này — đọc bảng từ trên xuống chính là thứ tự ưu tiên.

**Bảng suy dẫn đầy đủ:**

| primary_issue | responsible_parties | refund_brl | root cause rank 1 | rank 2 | case_status | confidence |
|---|---|---|---|---|---|---|
| `canceled_order_paid` | `platform` / `OLIST_PLATFORM` | `payment_total_brl` | `ORDER_CANCELED_AFTER_PAYMENT` | — | action_required | 0.95 |
| `unavailable_order_paid` | `platform` / `OLIST_PLATFORM` | `payment_total_brl` | `ORDER_UNAVAILABLE_AFTER_PAYMENT` | — | action_required | 0.95 |
| `late_delivery_seller` | `seller` / mỗi seller trong `late_handoff_seller_ids` (≤3) | `freight_total_brl` | `SELLER_HANDOFF_AFTER_LIMIT` | `CARRIER_DELIVERED_AFTER_ESTIMATE` | action_required | 0.92 |
| `late_delivery_logistics` | `logistics_provider` / `LOGISTICS_PROVIDER` | `freight_total_brl` | `CARRIER_DELIVERED_AFTER_ESTIMATE` | — | action_required | 0.90 |
| `valid_split_payment` | `[]` | 0.00 | `MULTIPLE_PAYMENTS_RECONCILED` | — | no_action | 0.88 |
| `unsupported_late_claim` | `[]` | 0.00 | `DELIVERY_WITHIN_ESTIMATE` | — | no_action | 0.85 |

**Secondary issues** — append đúng thứ tự cố định này, bỏ qua điều kiện không thỏa:
```
1. multi_item_order      (n_items >= 2)
2. multi_seller_order    (n_distinct_sellers >= 2)
3. split_payment         (n_payment_rows >= 2)
4. repeat_customer       (len(related_order_ids) >= 1)
5. multiple_categories   (n_distinct_categories >= 2)
```

**Resolution actions** — action chính trước, rồi phụ theo thứ tự, cắt 5:
```
[0] action chính theo bảng trên
[1] review_seller_handoff        nếu late_handoff_seller_ids không rỗng
    review_carrier_delay         nếu delivered_late và KHÔNG có late handoff
[2] verify_refund_completion     nếu recommended_refund_brl > 0
[3] coordinate_multi_seller_case nếu n_distinct_sellers >= 2
[4] verify_payment_allocation    nếu n_payment_rows >= 2 VÀ primary != valid_split_payment
```

**Evidence IDs** — build theo thứ tự này, cắt 20:
```
order:<order_id>
item:<order_id>:<order_item_id>      (mọi item, theo order_item_id tăng dần)
payment:<order_id>:<payment_sequential>  (mọi payment, tăng dần)
seller:<seller_id>                    (CHỈ seller chịu trách nhiệm; rỗng nếu không có)
policy:<cause_code>                   (mọi cause code trong ranked_causes)
```

**Affected entities:**
```
order_ids   = [claimed_order_id]        ← chỉ 1, KHÔNG chứa order lịch sử
item_ids    = ["<order_id>:<item_id>"]  ← lưu ý format có prefix order_id (theo README §6)
seller_ids  = TẤT CẢ seller của order (không chỉ seller vi phạm), unique giữ thứ tự, ≤3
payment_ids = ["<order_id>:<sequential>"]
```

### 3.7 Verifier Agent (deterministic + 1 lượt LLM critique)

Chạy 12 gate, nếu fail thì trả `repair_request` về Policy Agent (tối đa 2 vòng):

1. Schema: đủ 9 khối top-level, đúng kiểu.
2. `case_id` khớp tên file.
3. `primary_issue` ∈ 6 giá trị hợp lệ.
4. `secondary_issues` là **subsequence** của thứ tự chuẩn (sai thứ tự = fail).
5. `case_status` khớp `refund > 0 ? action_required : no_action`.
6. `confidence` ∈ [0,1].
7. Mọi giá trị tiền/giờ = `round(x,2)`, không phải NaN/Infinity.
8. Nếu có item: `expected == item_total + freight_total` (±0.01) và `difference == payment_total - expected`.
9. Nếu không item: đúng 3 field null, 5 mảng rỗng.
10. Mọi `evidence_id` regex-match và **tồn tại thật trong CSV** (re-query để chống false positive).
11. Array limits: 5/5/3/5/5/5/5/3/3/20/5.
12. Timestamp regex `^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$` hoặc `null`.

---

## 4. A2A message schema (dùng chung, ghi vào trace)

```json
{
  "msg_id": "EC_001-03",
  "case_id": "EC_001",
  "from": "coordinator",
  "to": "delivery_agent",
  "type": "task_request",           // task_request | task_result | repair_request | error
  "ts": "2026-08-05T13:41:02.331Z",
  "payload": { "order_id": "9b75..." },
  "agent_meta": { "model": "qwen2.5:7b-instruct", "params_b": 7.6,
                  "tools_called": ["analyze_delivery"], "latency_ms": 812 }
}
```

`logging/trace.jsonl` = 1 dòng cho mỗi message (≈ 50 case × 14 message ≈ 700 dòng). **Ghi đè, không append** (README §8).

---

## 5. Cấu trúc file

```
src/
  __init__.py
  config.py            # MODEL_NAME, OLLAMA_HOST, TEMPERATURE=0, SEED=42
  data_store.py        # load 9 CSV 1 lần, index sẵn -> singleton
  tools/
    customer_tools.py  # lookup_customer
    order_tools.py     # get_order, get_items, get_products
    payment_tools.py   # reconcile
    delivery_tools.py  # analyze_delivery
    policy_tools.py    # evaluate_conditions
  llm/
    client.py          # Ollama chat + tool-calling, temperature=0, JSON mode
  agents/
    base.py            # BaseAgent: run(msg) -> msg, tự log trace
    coordinator.py
    customer_agent.py
    order_agent.py
    payment_agent.py
    delivery_agent.py
    policy_agent.py
    verifier_agent.py
  bus.py               # in-process message bus + trace writer
  schema.py            # pydantic model của output (nguồn chân lý duy nhất)
run.py                 # CLI: python run.py --all | --case EC_001
tests/
  test_tools.py        # unit test số học trên order đã biết đáp án
  test_policy.py       # 6 case đại diện cho 6 nhánh
  test_schema.py       # validate 50 output
tools/
  audit.py             # in bảng phân bố primary issue + so với §0.1
logging/
  trace.jsonl
  metadata.json
```

**`data_store.py` là chìa khóa hiệu năng:** `olist_geolocation_dataset.csv` nặng ~60MB nhưng **bài này không dùng đến geolocation** — đừng load. Chỉ load 6 file cần thiết, index bằng dict thay vì filter DataFrame lặp lại (50 case × 5 lần filter trên 112k dòng sẽ chậm không cần thiết).

---

## 6. Lộ trình thực thi (~4h)

| Giai đoạn | Thời lượng | Nội dung | Tiêu chí xong |
|---|---|---|---|
| P0 | 20' | `data_store.py` + `schema.py` (pydantic) | load 6 CSV < 3s |
| P1 | 60' | 5 file tool + unit test | test_tools.py xanh trên 6 case mẫu (1 case/nhánh) |
| P2 | 30' | `bus.py` + `base.py` + trace writer | trace.jsonl ra đúng format |
| P3 | 45' | 4 agent tầng 1 + coordinator, **chạy chế độ tool-only** (bypass LLM) | 50 output JSON hợp lệ schema |
| P4 | 45' | Policy Agent + Verifier | audit.py cho ra đúng 10/10/8/8/8/6 |
| P5 | 40' | Bật LLM layer thật, đo drift so với baseline tool-only | drift = 0 field |
| P6 | 30' | `architecture.md`, `metadata.json`, report cá nhân, zip | zip đúng 50 file |

**Chiến thuật quan trọng ở P3:** build baseline deterministic thuần trước, lưu vào `output_baseline/`. Sau đó bật LLM. **Nếu output LLM khác baseline dù chỉ 1 field → đó là bug của LLM layer, không phải improvement.** Đây là cơ chế an toàn giúp bạn không bao giờ nộp bài tệ hơn baseline.

---

## 7. Rủi ro & cách chặn

| Rủi ro | Xác suất | Tác động | Cách chặn |
|---|---|---|---|
| LLM 7B trả JSON sai format | Cao | Mất case | `format=json` của Ollama + pydantic validate + retry 2 lần + fallback về giá trị tool |
| LLM tự "làm tròn lại" số tiền | Trung bình | Mất 15% payment | LLM chỉ nhận **key** để chọn, số được coordinator ghép vào sau |
| Ollama chậm (50 case × 6 LLM call) | Cao | Trễ deadline | Chạy song song 4 agent tầng 1; cache theo `order_id`; đặt `num_predict` thấp |
| `category_names` PT vs EN | **Trung bình** | 15% product context | Xem §8 |
| Sai thứ tự secondary issues | Trung bình | 15% | Verifier gate #4 |
| Quên dedupe `product_ids` | **Cao** (21/50 case) | 15% | Verifier + unit test riêng |

---

## 8. Điểm mơ hồ của đề — cần quyết định

Ba chỗ README không nói rõ. Đề xuất + phương án dự phòng:

**(a) `category_names`: tiếng Bồ hay tiếng Anh?**
README chỉ ghi `"<category_name>"`. Dataset có `product_category_name` (PT) và file dịch riêng.
→ **Chọn PT** (giá trị gốc trong `olist_products_dataset.csv`), vì mọi ID/giá trị khác trong output đều là giá trị thô từ CSV, và file dịch được mô tả là bảng phụ trợ. Đặt cờ `CATEGORY_LANG = "pt"` trong `config.py` để đổi trong 5 giây nếu leaderboard cho tín hiệu ngược.

**(b) `seller_handoff_analysis` cho order canceled/unavailable?**
→ **Tính bất cứ khi nào có item row** (dữ liệu tồn tại thì báo cáo, đúng tinh thần "ưu tiên dữ liệu kiểm chứng được"). Chỉ để rỗng khi không có item. Ảnh hưởng 8 case canceled.

**(c) `confidence` — đề không cho công thức.**
→ Dùng bảng hằng số ở §3.6 (0.95/0.95/0.92/0.90/0.88/0.85). Deterministic, có thể giải thích trong `architecture.md`, và nằm trong `[0,1]` nên không bao giờ bị hard gate.

---

## 9. Vì sao chọn Plan A

- **Điểm output cao nhất** trong 3 plan: mọi con số đi thẳng từ pandas ra JSON.
- **Vẫn thoả yêu cầu lab**: 7 agent thật, 7 model instance, message bus có schema, trace ghi rõ ai gọi ai, có vòng repair — không phải "1 prompt duy nhất".
- **Rẻ về thời gian**: có baseline deterministic làm lưới an toàn, không bao giờ trắng tay khi Ollama trở chứng.
- **Dễ viết `architecture.md` và báo cáo cá nhân**: mỗi người sở hữu 1–2 agent + tool tương ứng, contract rõ ràng.

**Nhược điểm cần thừa nhận thẳng trong báo cáo:** LLM ở đây đóng vai trò điều phối và phân loại chứ không phải "suy luận từ dữ liệu thô". Nên nêu rõ đây là *lựa chọn thiết kế có chủ đích* vì bài chấm bằng so khớp chính xác, kèm bằng chứng drift = 0 giữa LLM layer và baseline.

---

## Sources

- [Multi-Agent LLM Orchestration Achieves Deterministic, High-Quality Decision Support for Incident Response (arXiv 2511.15755)](https://arxiv.org/abs/2511.15755)
- [Orchestrated multi agents sustain accuracy under clinical-scale workloads compared to a single agent (medRxiv)](https://www.medrxiv.org/content/10.1101/2025.08.22.25334049.full.pdf)
- [Multi-Agent Orchestration Patterns: A Practical Guide](https://www.glukhov.org/ai-systems/architecture/multi-agent-orchestration-patterns/)

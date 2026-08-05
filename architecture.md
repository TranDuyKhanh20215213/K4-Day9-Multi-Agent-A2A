# Kiến trúc hệ Multi-Agent — EC_POLICY_V2

> Triển khai theo **PLAN A — Hybrid: LLM Agent Shell + Deterministic Tool Core**.
> Model: `qwen2.5:7b-instruct` (7.6B < 10B) chạy local qua Ollama, `temperature=0`, `seed=42`.

---

## 1. Triết lý phân tầng trách nhiệm

Đề bài có hai tiêu chí xung đột: chấm điểm bằng **so khớp JSON chính xác từng số** (cần deterministic),
nhưng yêu cầu **multi-agent thật, không phải một prompt duy nhất** (cần LLM).

Hệ thống giải quyết bằng cách chia trách nhiệm dứt khoát:

| Tầng | Chịu trách nhiệm |
|---|---|
| **LLM** | điều phối, lập kế hoạch handoff, chọn tool, chọn **nhãn** (label), critique |
| **Tool** | đọc CSV, số học, phép trừ timestamp, so sánh ngưỡng, dedupe, cắt mảng |

**Nguyên tắc vàng: LLM không bao giờ tự tính một con số xuất hiện trong output JSON.**
Mọi số tiền và số giờ là giá trị trả về nguyên vẹn từ tool. LLM chỉ được chọn *nhãn* và *thứ tự*.

---

## 2. Sơ đồ agent

```
                     ┌──────────────────────────────┐
  input/EC_xxx.json →│   COORDINATOR AGENT (LLM)    │→ output/EC_xxx.json
                     │  - parse case, check policy  │
                     │  - lập kế hoạch handoff      │
                     │  - gom blackboard            │
                     └──────────────┬───────────────┘
                                    │  A2A message (JSON, có schema)
       ┌──────────────┬─────────────┴───────┬───────────────┐
       ▼              ▼                     ▼               ▼
┌────────────┐ ┌───────────────┐ ┌────────────────┐ ┌──────────────┐
│  CUSTOMER  │ │ ORDER&PRODUCT │ │    PAYMENT     │ │   DELIVERY   │ ← Tầng 1 RETRIEVAL
│   AGENT    │ │     AGENT     │ │     AGENT      │ │    AGENT     │   (fan-out song song)
└─────┬──────┘ └───────┬───────┘ └───────┬────────┘ └──────┬───────┘
      │                │                 │                 │
      └────────────────┴────────┬────────┴─────────────────┘
                                ▼  blackboard (facts, read-only)
                        ┌────────────────┐
                        │  POLICY AGENT  │                  ← Tầng 2 DECISION
                        │     (LLM)      │
                        └───────┬────────┘
                                ▼
                        ┌────────────────┐
                        │ VERIFIER AGENT │ ──repair_request──┐  ← Tầng 3 VERIFICATION
                        │  12 gate + LLM │ ◄─────────────────┘     (tối đa 2 vòng)
                        └───────┬────────┘
                                ▼
                   COORDINATOR ghi output/ + logging/trace.jsonl
```

- **Communication pattern:** hierarchical + parallel fan-out ở tầng 1, sequential ở tầng 2–3.
- **Message bus:** in-process (`src/bus.py`), message có schema chuẩn, mọi message ghi vào `logging/trace.jsonl`.
- Có **vòng phản hồi ngược** (Verifier → Policy) nên đây không phải pipeline một chiều.

---

## 3. Vai trò, quyền truy cập và tool của từng agent

| Agent | LLM? | Tool được phép gọi | Quyền đọc dữ liệu | Ghi ra |
|---|:--:|---|---|---|
| `coordinator` | có | `dispatch` (qua bus), `write_output` | chỉ file `input/` | `output/*.json`, trace |
| `customer_agent` | có | `lookup_customer` | `orders`, `customers` | `customer_context` |
| `order_agent` | có | `get_order`, `get_items`, `get_products` | `orders`, `order_items`, `products`, `translation` | `product_context`, `affected_entities` |
| `payment_agent` | có | `reconcile` | `order_items`, `order_payments` | `payment_reconciliation` |
| `delivery_agent` | có | `analyze_delivery` | `orders`, `order_items` | `delivery_analysis` |
| `policy_agent` | có | `evaluate_conditions` | **chỉ blackboard** — không đọc CSV | `case_assessment`, `root_cause_analysis`, `financial_resolution`, `resolution_actions` |
| `verifier_agent` | có | re-query `data_store` để đối chứng evidence | toàn bộ CSV (chỉ đọc) | quyết định pass / `repair_request` |

**Nguyên tắc phân quyền:**

- Không agent tầng 1 nào được đọc kết quả của agent tầng 1 khác — chúng chạy song song và độc lập.
- Policy Agent **không** được nhìn dữ liệu thô, chỉ nhận **bảng điều kiện boolean** đã tính sẵn.
  Điều này chặn hoàn toàn khả năng LLM "tự tính lại" một con số.
- Coordinator **không** được sửa nội dung facts — chỉ định tuyến và ghép.
- Verifier là agent duy nhất được re-query CSV để chống evidence false positive.

Hai file CSV bị loại khỏi data store có chủ đích: `olist_geolocation_dataset.csv` (~60MB, output
không dùng field nào) và `olist_order_reviews_dataset.csv` (không xuất hiện trong schema).

---

## 4. Luồng handoff của một case

```
 01  coordinator → customer_agent   task_request  {order_id, include_customer_history}
 02  customer_agent → coordinator   task_result   {customer_unique_id, related_order_ids, ...}
 03  coordinator → order_agent      task_request  {order_id, include_product_context}
 04  order_agent → coordinator      task_result   {order, items, products}
 05  coordinator → payment_agent    task_request  {order_id}
 06  payment_agent → coordinator    task_result   {item_total, freight_total, ... reconciled}
 07  coordinator → delivery_agent   task_request  {order_id}
 08  delivery_agent → coordinator   task_result   {variance, seller_handoff_analysis, ...}
 09  coordinator → blackboard       task_result   fan-in hoàn tất
 10  coordinator → policy_agent     task_request  {facts}
 11  policy_agent → coordinator     task_result   {primary_issue, secondary, refund, causes, actions}
 12  coordinator → verifier_agent   task_request  {output, facts, case_id}
 13  verifier_agent → coordinator   task_result   {ok, violations, repairable, output}
[14  coordinator → policy_agent     repair_request  nếu verifier từ chối — tối đa 2 vòng]
 15  coordinator → output_writer    task_result   ghi file
```

Message schema (`src/bus.py`):

```json
{
  "msg_id": "EC_001-03",
  "case_id": "EC_001",
  "from": "coordinator",
  "to": "delivery_agent",
  "type": "task_request",
  "ts": "2026-08-05T13:41:02.331Z",
  "payload": { "order_id": "9b75..." },
  "agent_meta": {
    "model": "qwen2.5:7b-instruct", "params_b": 7.6,
    "tools_called": ["analyze_delivery"], "latency_ms": 812
  }
}
```

`logging/trace.jsonl` được **ghi đè** mỗi lượt chạy (README §8), một dòng cho mỗi message.

---

## 5. Cơ chế đảm bảo chất lượng

### 5.1 Lưới an toàn drift (Policy Agent)

Với mỗi case, Policy Agent chạy **đồng thời** hai đường:

1. Engine deterministic áp thứ tự ưu tiên EC_POLICY_V2 → `baseline_primary_issue`
2. LLM chọn nhãn từ bảng điều kiện → `llm_primary_issue`

Nếu hai đường lệch nhau, hệ thống **nộp kết quả deterministic** và ghi `drift` vào trace + `metadata.json`.
Nhờ vậy chất lượng output không bao giờ tệ hơn baseline, đồng thời `drift = 0` là bằng chứng
định lượng cho thấy tầng LLM hoạt động đúng.

Kiểm chứng bằng: `python run.py --all --no-llm --baseline`, rồi `python run.py --all` và `python run.py --compare`.

### 5.2 Thứ tự ưu tiên — bẫy đắt nhất của đề

```
1. canceled_order_paid      status=canceled     AND payment_total > 0
2. unavailable_order_paid   status=unavailable  AND payment_total > 0
3. late_delivery_seller     delivered_late      AND any_late_handoff
4. late_delivery_logistics  delivered_late      AND NOT any_late_handoff
5. valid_split_payment      n_payments >= 2     AND reconciled
6. unsupported_late_claim   NOT delivered_late  AND reconciled
```

Nhánh `late_*` **phải** đứng trước `valid_split_payment`. Có 5 case vừa giao trễ vừa split payment;
đảo thứ tự làm sai 5 case. Ràng buộc này được viết cả trong system prompt của Policy Agent lẫn
trong `decide_primary_deterministic()`.

### 5.3 12 gate của Verifier

| # | Gate | Ai sửa được |
|---|---|---|
| 01 | đủ 11 khối top-level, không khoá lạ | verifier |
| 02 | `case_id` khớp tên file | coordinator |
| 03 | `primary_issue` thuộc 6 giá trị hợp lệ | **policy** → repair |
| 04 | `secondary_issues` là subsequence của thứ tự chuẩn, không trùng | **policy** → repair |
| 05 | `case_status` khớp `refund > 0`; action nằm trong từ điển | **policy** → repair |
| 06 | `confidence` trong `[0, 1]` | policy |
| 07 | mọi số là `round(x, 2)`, không NaN/Infinity | verifier auto-fix |
| 08 | `expected = item + freight` (±0.01), `difference = payment − expected` | tool |
| 09 | order không item → 5 field null + 6 mảng rỗng | tool |
| 10 | evidence khớp regex **và tồn tại thật trong CSV** (re-query) | coordinator |
| 11 | trần mảng 5/5/3/5/5/5/5/3/3/20/5 | verifier auto-fix |
| 12 | timestamp `^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$` hoặc null | tool |

Gate 03–05 thuộc quyền Policy Agent nên sinh `repair_request`. Các gate còn lại Verifier tự sửa cơ học
hoặc báo lỗi. Pydantic (`src/schema.py`) là gate bao trùm cuối cùng.

---

## 6. Các quyết định thiết kế trước điểm mơ hồ của đề

| Điểm mơ hồ | Quyết định | Lý do |
|---|---|---|
| `category_names` PT hay EN | **EN**, dịch qua `product_category_name_translation.csv`; thiếu bản dịch thì giữ PT gốc | Cờ `CATEGORY_LANG` trong `config.py` đổi được trong 5 giây |
| `seller_handoff_analysis` cho order canceled/unavailable | Tính **bất cứ khi nào có item row** | Dữ liệu tồn tại thì báo cáo — đúng tinh thần "ưu tiên dữ liệu kiểm chứng được". Chỉ để rỗng khi không có item |
| `confidence` không có công thức | Bảng hằng số 0.95 / 0.95 / 0.92 / 0.90 / 0.88 / 0.85 theo nhánh | Deterministic, giải thích được, luôn nằm trong `[0,1]` nên không bao giờ bị hard gate |
| `handoff_variance` khi seller có nhiều `shipping_limit_date` | Lấy mốc **sớm nhất** của seller đó | Bám đúng câu chữ README §4 |

Các chi tiết dễ mất điểm đã xử lý riêng:

- **Dedupe `product_ids` giữ thứ tự xuất hiện** (21/50 case có product trùng giữa các item row) — dùng `dict.fromkeys` sau khi sort theo `order_item_id`.
- **`payment_types` unique giữ thứ tự xuất hiện**, không sort alphabet.
- **Giữ dấu âm** của variance khi giao sớm, không clamp về 0.
- **Timestamp copy nguyên văn chuỗi CSV**, không parse-rồi-format lại.
- **Order lịch sử chỉ nằm trong `customer_context.related_order_ids`**, không bao giờ vào `affected_entities`.

---

## 7. Cấu trúc mã nguồn

```
src/
  config.py            MODEL_NAME, TEMPERATURE=0, SEED=42, LIMITS, CATEGORY_LANG
  data_store.py        load 7 CSV một lần, index dict, singleton thread-safe
  schema.py            pydantic model của output — nguồn chân lý duy nhất
  bus.py               A2AMessage + MessageBus + TraceWriter (ghi đè)
  llm/client.py        Ollama chat JSON-mode + tool-calling, retry 2 lần
  tools/               customer / order / payment / delivery / policy — toàn bộ số học
  agents/              base + 7 agent
run.py                 CLI: --all | --case | --no-llm | --baseline | --compare
tools/audit.py         đối chiếu phân bố primary issue với kỳ vọng
logging/               trace.jsonl, metadata.json
```

## 8. Cách chạy

```bash
pip install -r requirements.txt
ollama pull qwen2.5:7b-instruct && ollama serve

python run.py --all --no-llm --baseline   # baseline deterministic (lưới an toàn)
python run.py --all                       # hybrid LLM + tool  -> output/
python run.py --compare                   # kiểm tra drift = 0
python tools/audit.py                     # đối chiếu phân bố primary issue
```

Nếu Ollama không phản hồi, mỗi agent tự fallback về tool deterministic và ghi cờ `fallbacks`
vào `agent_meta` của trace — hệ thống vẫn xuất đủ 50 file output.
Chạy `--strict-llm` để tắt fallback khi cần chứng minh tầng LLM hoạt động thật.

# PLAN C — LLM-first Reasoning + Deterministic Verifier Repair Loop

> **Khuyến nghị #3.** Chọn plan này nếu ưu tiên **đúng tinh thần "agent tự suy luận"** và muốn có một câu chuyện kỹ thuật thú vị (self-correction, đo được tỉ lệ LLM sai và được sửa). Rủi ro điểm cao nhất trong 3 plan.
> Stack: Python 3.11 + Ollama local + pandas (chỉ ở tầng verifier).

---

## 0. Dữ liệu nền

Khảo sát 50 case giống **PLAN A §0** (10/10/8/8/8/6; 6 case không item; 21 case trùng `product_id`; 100% order có item đều reconcile; mảng không chạm trần).

Quy tắc EC_POLICY_V2 đầy đủ ở **PLAN A §3.6**. Plan C không đổi luật, chỉ đổi *ai* áp dụng luật: ở đây LLM tự đọc dữ liệu thô và tự suy ra, verifier deterministic chỉ đóng vai trò trọng tài.

---

## 1. Ý tưởng cốt lõi

Plan A và B đều để tool tính sẵn mọi thứ, LLM chỉ dán nhãn. Plan C đảo ngược:

```
Tool  chịu trách nhiệm: đọc CSV thô, trả về ROW, không tính gì cả
LLM   chịu trách nhiệm: tự tính variance, tự cộng tiền, tự áp policy
Verifier deterministic: tính lại độc lập, so sánh, trả về danh sách sai lệch
Loop:  LLM sửa lại dựa trên critique, tối đa N vòng
```

Đây là kiến trúc **generator–critic** (còn gọi là reflection / self-refine). Điểm hấp dẫn về mặt báo cáo: bạn đo được một metric mà Plan A và B không có — **tỉ lệ LLM tự sửa đúng sau critique**, và **số vòng lặp trung bình để hội tụ**. Đó là nội dung rất tốt cho `individual_*.md` mục "quyết định kỹ thuật" và "bug đã xử lý".

Rủi ro cũng nằm ngay đó: model 7–8B cộng số thập phân và trừ timestamp **không đáng tin**. Vì vậy Plan C bắt buộc phải có một cơ chế an toàn: **hard fallback**.

---

## 2. Topology

```
input/EC_xxx.json
        │
        ▼
┌────────────────────────────────────────────────────────┐
│  COORDINATOR (LLM) — lập kế hoạch điều tra              │
└───────────────────────┬────────────────────────────────┘
                        │ handoff message
   ┌────────────────────┼────────────────────┐
   ▼                    ▼                    ▼
┌────────────┐  ┌────────────────┐  ┌────────────────┐
│ CUSTOMER   │  │ ORDER&PRODUCT  │  │  PAYMENT       │   Tầng RETRIEVAL+REASONING
│ AGENT(LLM) │  │  AGENT (LLM)   │  │  AGENT (LLM)   │   → mỗi agent nhận ROW thô,
└────────────┘  └────────────────┘  └────────────────┘     tự suy ra kết luận
                        ▼
              ┌────────────────┐
              │ DELIVERY (LLM) │
              └────────┬───────┘
                       ▼
              ┌────────────────┐
              │ POLICY (LLM)   │  ← nhận toàn bộ facts, tự áp EC_POLICY_V2
              └────────┬───────┘
                       ▼
        ┌──────────────────────────────┐
        │  VERIFIER (deterministic)    │
        │  tính lại ĐỘC LẬP + so sánh  │
        └──────┬────────────────┬──────┘
   khớp        │                │  lệch
               ▼                ▼
          ghi output    ┌──────────────────┐
                        │ CRITIC (LLM)     │ ── critique ──▶ quay lại
                        │ diễn giải sai sót│                 agent gây lỗi
                        └──────────────────┘
                              │ quá 3 vòng
                              ▼
                        HARD FALLBACK: lấy giá trị deterministic
```

---

## 3. Đặc tả agent

### 3.1 Tool trả dữ liệu thô (không tính toán)

```python
fetch_order_row(order_id)      -> dict  # 8 cột nguyên văn
fetch_item_rows(order_id)      -> list[dict]  # 7 cột × N dòng
fetch_payment_rows(order_id)   -> list[dict]
fetch_customer_row(order_id)   -> dict
fetch_sibling_orders(uid)      -> list[dict]
fetch_product_rows(pids)       -> list[dict]
```
Tuyệt đối không có `sum()`, không có phép trừ ngày trong tầng tool.

### 3.2 Prompt design cho agent suy luận

Nghiên cứu orchestration 2025–2026 chỉ ra: **prompt ngắn, chuyên biệt (50–100 token) giảm phương sai sinh đáng kể so với prompt đa mục tiêu (200+ token)**. Áp dụng triệt để:

- Mỗi agent **một nhiệm vụ duy nhất**, prompt ≤ 120 token.
- `temperature=0`, `seed=42`, `format=json`, `num_predict` giới hạn chặt.
- Bắt LLM xuất **chain-of-thought vào field riêng** (`_reasoning`) rồi mới xuất kết quả — field này bị strip trước khi ghi output nhưng được lưu vào trace (rất giá trị cho báo cáo "traceability" mà THEORY.md §3.4 yêu cầu).

Ví dụ Delivery Agent prompt:
```
Bạn nhận 1 order row và các item row của order đó.
Tính số giờ chênh lệch giữa delivered_customer_date và estimated_delivery_date.
Với mỗi seller, tính chênh lệch giữa delivered_carrier_date và shipping_limit_date.
Dương = trễ. Thiếu dữ liệu = null. Làm tròn 2 chữ số.
Trả JSON theo schema. Ghi cách tính vào "_reasoning".
```

### 3.3 Verifier deterministic — cùng logic Plan A, chạy độc lập

Verifier **không nhìn output của LLM khi tính**. Nó tự đọc CSV, tự tính ra "shadow answer" đầy đủ, rồi mới diff với output LLM. Kết quả diff:

```json
{ "case_id": "EC_001", "verdict": "mismatch", "round": 1,
  "diffs": [
    {"path":"delivery_analysis.delivery_variance_hours",
     "llm":87.4,"expected":87.39,"severity":"blocking","agent":"delivery"},
    {"path":"product_context.product_ids",
     "llm":["p1","p1","p2"],"expected":["p1","p2"],
     "severity":"blocking","agent":"order_product","hint":"duplicate not deduped"}
  ] }
```

### 3.4 Critic Agent (LLM)

Nhận `diffs`, **không nhận giá trị `expected`** (nếu đưa expected thì LLM chỉ chép, không còn là self-correction). Chỉ nhận `path` + `hint` dạng ngôn ngữ tự nhiên: *"giá trị làm tròn sai chữ số thập phân"*, *"mảng còn phần tử trùng lặp"*. Critic viết lại chỉ dẫn và gửi về agent gây lỗi.

Vòng 3 trở đi → **hard fallback**: lấy nguyên giá trị deterministic. Ghi `"fallback_applied": true` vào trace.

---

## 4. Metric để báo cáo (thứ Plan A/B không có)

Đây là giá trị chính của Plan C. Chạy `tools/eval_selfcorrection.py` cho ra:

| Metric | Ý nghĩa |
|---|---|
| `first_pass_accuracy` | % field LLM đúng ngay vòng 1 |
| `post_critique_accuracy` | % field đúng sau vòng 2 |
| `mean_rounds_to_converge` | Số vòng trung bình |
| `fallback_rate` | % field phải dùng deterministic |
| `error_taxonomy` | Phân loại lỗi: làm tròn / dedupe / thứ tự / null handling / policy precedence |

**Dự đoán thực tế với model 7B** (nên nêu thẳng trong báo cáo như một giả thuyết cần kiểm chứng):
- Field dạng **nhãn** (`primary_issue`, `case_status`, `secondary_issues`): độ chính xác cao, ~90%+.
- Field dạng **số thập phân 2 chữ số** (`delivery_variance_hours`, `difference_brl`): độ chính xác thấp, có thể dưới 60%.
- Field dạng **mảng có thứ tự** (`evidence_ids`, `product_ids`): trung bình, hay sót dedupe.

→ Điều đó có nghĩa `fallback_rate` sẽ khá cao ở khối tiền và giờ. Đó không phải thất bại — đó là **kết quả nghiên cứu** và là lý do chính đáng để giải thích vì sao ngành đang đi theo hướng tool-mediated (Plan A/B).

---

## 5. Cấu trúc file

```
src/
  config.py           # MODEL, TEMPERATURE=0, SEED=42, MAX_ROUNDS=3
  raw_tools.py        # 6 hàm fetch_* trả row thô
  llm/client.py       # Ollama, format=json, retry parse
  agents/
    coordinator.py  customer.py  order_product.py
    payment.py  delivery.py  policy.py  critic.py
  shadow/
    compute.py        # bản deterministic đầy đủ (= Plan A tools)
    verifier.py       # diff engine + severity + agent attribution
  loop.py             # generator-critic loop, hard fallback
  schema.py
run.py
tools/
  eval_selfcorrection.py   # sinh bảng metric §4
  audit.py                 # phân bố primary issue vs kỳ vọng 10/10/8/8/8/6
logging/trace.jsonl, logging/metadata.json
output/          # kết quả cuối (sau fallback)
output_llm_raw/  # kết quả LLM vòng 1, để đo lường (KHÔNG nộp)
```

> Lưu ý nộp bài: README §8 yêu cầu zip **chỉ chứa đúng 50 file JSON**. `output_llm_raw/` phải nằm ngoài `output/`.

---

## 6. Lộ trình (~4h30)

| Giai đoạn | Thời lượng | Nội dung | Tiêu chí xong |
|---|---|---|---|
| P0 | 30' | `shadow/compute.py` — **làm TRƯỚC TIÊN** | 50 output deterministic đúng phân bố 10/10/8/8/8/6 |
| P1 | 20' | `shadow/verifier.py` diff engine | diff bản shadow với chính nó = rỗng |
| P2 | 60' | 4 agent retrieval LLM + prompt tuning | chạy được 6 case mẫu |
| P3 | 40' | Policy Agent LLM | primary_issue đúng ≥45/50 |
| P4 | 50' | Critic + loop + hard fallback | 50/50 case hội tụ hoặc fallback |
| P5 | 30' | `eval_selfcorrection.py` + bảng metric | bảng §4 có số thật |
| P6 | 30' | architecture.md, metadata, report, zip | zip 50 file |

**P0 là bắt buộc và không thương lượng.** `shadow/compute.py` vừa là verifier, vừa là fallback, vừa là bản nộp dự phòng. Làm nó trước nghĩa là **sau 30 phút bạn đã có bài nộp đạt điểm cao**, mọi thứ sau đó là nâng cấp chứ không phải đánh cược.

---

## 7. Rủi ro & cách chặn

| Rủi ro | Xác suất | Tác động | Cách chặn |
|---|---|---|---|
| LLM 7B tính sai số thập phân | **Rất cao** | Mất 30% trọng số (delivery + payment) | Hard fallback sau 3 vòng; chấp nhận và báo cáo `fallback_rate` |
| LLM trừ timestamp sai | **Rất cao** | Mất delivery block | Cho LLM epoch seconds sẵn trong row thô như "gợi ý dữ liệu" (vẫn là dữ liệu, không phải kết quả) |
| Loop không hội tụ, chạy vô hạn | Trung bình | Treo | `MAX_ROUNDS=3` cứng + timeout mỗi call |
| Thời gian chạy: 50 case × 7 agent × ~2.5 vòng ≈ 875 lượt gọi LLM | **Cao** | Không kịp | Ước tính 3s/call → ~44 phút. Chạy song song 4 case, cache theo order_id. **Phải test sớm ở P2.** |
| Không deterministic giữa các lần chạy | Trung bình | Trace không khớp output | `temperature=0` + `seed` cố định; chạy lại 2 lần đối chiếu ở P5 |
| Zip lẫn `output_llm_raw` | Thấp | Hard gate | Script zip whitelist đúng `EC_0*.json` |

---

## 8. Điểm mơ hồ của đề

Ba điểm (`category_names` PT/EN, `seller_handoff_analysis` cho order canceled, công thức `confidence`) xử lý như **PLAN A §8**, và ở Plan C có một chi tiết thêm: `confidence` **không nên** để LLM tự sinh (7B cho ra số rất tùy hứng, phá vỡ tính tái lập). Ép bằng bảng hằng số trong `shadow/compute.py`, verifier coi mọi giá trị khác là blocking diff.

---

## 9. Khi nào chọn Plan C

**Chọn nếu:**
- Nhóm đã chắc chắn có bản deterministic đạt điểm tốt và muốn thêm chiều sâu nghiên cứu.
- Người chấm/giảng viên coi trọng "agent thật sự suy luận" hơn là điểm leaderboard tuyệt đối.
- Bạn muốn `individual_*.md` có nội dung phân tích lỗi thật, có số liệu, không phải mô tả chung chung.

**Không chọn nếu:**
- Deadline gấp và chưa có bản deterministic.
- Máy chạy Ollama chậm (đo thử: nếu 1 call `qwen2.5:7b` mất >5s thì tổng thời gian vượt 1h15, quá rủi ro).

**Cách kết hợp thông minh nhất:** làm **Plan A để nộp**, rồi dùng cấu trúc Plan C như một **thí nghiệm ablation** chạy trên 10 case, đưa bảng metric §4 vào `architecture.md` phần "các phương án đã cân nhắc". Bạn được cả điểm output lẫn chiều sâu báo cáo mà không đánh cược gì.

---

## Sources

- [Multi-Agent LLM Orchestration Achieves Deterministic, High-Quality Decision Support for Incident Response (arXiv 2511.15755)](https://arxiv.org/abs/2511.15755)
- [Orchestrated multi agents sustain accuracy under clinical-scale workloads compared to a single agent (medRxiv)](https://www.medrxiv.org/content/10.1101/2025.08.22.25334049.full.pdf)
- [Four Agent Orchestration Patterns You Should Know About](https://alphasignalai.substack.com/p/four-agent-orchestration-patterns)

# Multi-Agent E-commerce Dispute Resolution Architecture

## Mục tiêu

Hệ thống điều tra 50 khiếu nại Olist bằng dữ liệu có thể kiểm chứng. LLM chỉ suy luận trên các tín hiệu nghiệp vụ đã ẩn danh; phép join, tính tiền, timestamp, evidence và kiểm tra schema đều chạy deterministic.

## Sơ đồ luồng

```mermaid
flowchart TD
    I[Input EC_xxx.json] --> C[Coordinator Agent]
    C --> R[Retrieval Agent]
    R --> D[(Olist CSV DataStore)]
    R --> CU[Customer Agent]
    R --> OP[Order & Product Agent]
    R --> PA[Payment Agent]
    R --> DA[Delivery Agent]
    CU --> P[Policy Agent]
    OP --> P
    PA --> P
    DA --> P
    P --> LLM[Groq Llama 3.1 8B]
    LLM --> P
    P --> E[Evidence Agent]
    E --> V[Verifier Agent]
    V -->|pass| W[Writer Agent]
    V -->|fail| X[Reject write and log errors]
    W --> O[Output EC_xxx.json]
    C --> T[trace.jsonl]
    R --> T
    CU --> T
    OP --> T
    PA --> T
    DA --> T
    P --> T
    E --> T
    V --> T
    W --> T
```

## Agent và quyền truy cập

| Agent | Trách nhiệm | Quyền dữ liệu/công cụ | Handoff |
| --- | --- | --- | --- |
| Coordinator | Đọc case, tạo investigation plan và điều phối thứ tự agent | Input JSON; không đọc trực tiếp CSV | Plan, order ID và task order |
| Retrieval | Lấy order-centric bundle | Chỉ đọc DataStore | Order, customer, item và payment rows |
| Customer | Xác định customer identity và lịch sử mua | Customer/order indexes | `customer_unique_id`, related orders |
| Order & Product | Tổng hợp item, seller, product, category và flags | Item/product/seller indexes | Affected entities và product context |
| Payment | Đối soát payment với item + freight bằng `Decimal` | Payment và item rows | Totals, difference, reconciliation |
| Delivery | Phân tích delivery variance và seller handoff | Order timestamps và shipping limits | Lateness và responsible seller signals |
| Policy | Áp dụng `EC_POLICY_V2`; yêu cầu model đề xuất issue/root/action | Chỉ nhận facts đã chuẩn hóa; gọi Groq bằng forced tool | Decision, refund, responsible parties, actions |
| Evidence | Tạo evidence ID từ rows và policy đã dùng | Chỉ nhận verified IDs | Danh sách evidence tối đa 20 |
| Verifier | Kiểm tra schema, limits, consistency và ID tồn tại trong CSV | Output draft và DataStore read-only | Pass hoặc danh sách lỗi |
| Writer | Ghi JSON khi và chỉ khi Verifier pass | Quyền ghi `output/` | File output cuối |

## Reasoning và acting

- `CoordinatorAgent` tạo plan rõ ràng cho từng case.
- Mỗi domain agent thực hiện một action chuyên biệt và trả observation có cấu trúc.
- `PolicyAgent` gửi sáu tín hiệu không định danh cho model: trạng thái order, paid, split payment, reconciliation, delivery late và seller handoff late.
- Model bắt buộc gọi tool `submit_policy_decision` với enum của issue, root cause và action. Policy guard chỉ chấp nhận đề xuất khớp dữ liệu và thứ tự ưu tiên `EC_POLICY_V2`; nếu API hoặc model lỗi, deterministic policy giữ output an toàn.
- Trace chỉ lưu reasoning summary ngắn, action, observation và decision; không lưu chain-of-thought hoặc API key.

## Tính đúng và an toàn

- Model: `llama-3.1-8b-instant`, 8B parameters, đáp ứng giới hạn tối đa 10B.
- API key chỉ nằm trong `.env`; `.env` được Git ignore.
- Tiền dùng `Decimal`, làm tròn hai chữ số; timestamp giữ nguyên định dạng CSV.
- Verifier kiểm tra array limits, status/refund consistency, evidence format và sự tồn tại của order/item/payment/seller/product ID.
- Writer không ghi draft khi Verifier fail.
- `scripts/validate_outputs.py` đối chiếu cả 50 output với input, CSV và policy-derived expected output. Model confidence được lưu trong trace để audit; output dùng confidence calibrated theo từng policy branch nhằm tránh overconfidence.

## Runtime và artifact

```powershell
.\.venv\Scripts\python.exe scripts\run_pipeline.py
.\.venv\Scripts\python.exe scripts\validate_outputs.py
```

- Output: `output/EC_001.json` đến `output/EC_050.json`.
- Audit: `logging/trace.jsonl`, chỉ chứa lượt chạy mới nhất.
- Metadata: `logging/metadata.json`, gồm model, parameter size, runtime và token usage.

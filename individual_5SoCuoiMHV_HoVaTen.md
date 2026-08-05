# Member Role Report - Day 9: Multi Agent A2A

## 1. Thông tin cá nhân

| Thông tin | Nội dung |
| --- | --- |
| Họ và tên | Lê Nhật Hoàng |
| MSSV | 2A202601128 |
| Khóa/Lớp | K4 |
| Vai trò chính | Multi-agent pipeline, model integration và verification |
| Ngày hoàn thành | 2026-08-05 |

## 2. Vai trò và phạm vi công việc

### Phần việc sở hữu

| Module/deliverable | File/hàm phụ trách | Input nhận vào | Output bàn giao | Trạng thái |
| --- | --- | --- | --- | --- |
| Orchestration và domain agents | `src/ecommerce_agents/agents.py`, `pipeline.py` | Input case và Olist CSV | Structured handoff, output JSON và trace | Hoàn thành |
| Policy model và guard | `llm.py`, `policy.py` | Verified anonymous facts | Issue, root cause, action và reasoning summary | Hoàn thành |
| Verification | `verifier.py`, `scripts/validate_outputs.py` | Output draft, input và DataStore | Schema/data/policy validation | Hoàn thành |

### Việc hỗ trợ ngoài phạm vi chính

| Hoạt động | Thành viên/module được hỗ trợ | Kết quả |
| --- | --- | --- |
| Phân tích đề bài và output schema | Pipeline chung | Xác định policy priority, evidence format và array limits |
| Kiểm thử end-to-end | Submission artifacts | 50 output hợp lệ, trace và metadata của lượt chạy thật |

## 3. Kết quả theo vai trò

| Nhiệm vụ đã thực hiện | File/hàm/artifact liên quan | Kết quả bàn giao | Cách xác minh |
| --- | --- | --- | --- |
| Xử lý 50 dispute case | `output/EC_*.json` | Đúng 50 output | `scripts/validate_outputs.py` |
| Tích hợp Llama 3.1 8B qua Groq | `llm.py`, `policy.py` | 50/50 model call thành công và accepted | `logging/metadata.json` |
| Ghi audit agent | `logging/trace.jsonl` | 900 event, 50 plan, 50 verifier pass | Đếm event trong trace |

Artifact chính là 50 JSON trong `output/`. Lượt chạy cuối có 50 model call thành công, 0 fallback, 0 verifier error; token usage là 36.800 input và 3.026 output token.

## 4. Giải thích phần kỹ thuật đã thực hiện

### Vấn đề cần giải quyết

Mỗi khiếu nại phải được đối chiếu qua order, customer, item, payment, product và seller. Hệ thống phải phân biệt lỗi seller với logistics, tính refund chính xác và không tạo evidence không tồn tại.

### Cách triển khai

`DataStore` tải CSV một lần và tạo index theo khóa join. Coordinator tạo plan; Retrieval lấy order bundle; các domain agent tạo facts độc lập. Payment dùng `Decimal`; Delivery so sánh timestamp; Policy áp dụng priority của `EC_POLICY_V2` và gọi model bằng forced tool schema. Kết quả model phải khớp deterministic guard. Evidence chỉ được tạo từ ID nguồn và Writer chỉ ghi khi Verifier pass.

### Input, output và contract

| Thành phần | Mô tả |
| --- | --- |
| Input | `input/EC_001.json` đến `EC_050.json`, liên kết tới Olist bằng `claimed_order_id` |
| Output | JSON đúng schema README trong `output/`, cùng trace và metadata |
| Module phụ thuộc | `DataStore`, domain agents, Policy Agent và Groq API |
| Module sử dụng output | Evidence Agent, Verifier Agent và Writer Agent |
| Điều kiện lỗi cần xử lý | Missing rows, null timestamp, API/rate-limit error, invalid enum, fabricated ID và schema overflow |

### Cách xác minh

```powershell
.\.venv\Scripts\python.exe -m compileall -q src scripts
.\.venv\Scripts\python.exe scripts\validate_outputs.py
git diff --check
```

- **Kết quả mong đợi:** 50 file, `valid: true`, không có lỗi schema/data/policy.
- **Kết quả thực tế:** 50 file, `valid: true`, `errors: {}`.
- **Artifact/log:** `output/`, `logging/trace.jsonl`, `logging/metadata.json`; không chứa secret.

## 5. Một quyết định kỹ thuật quan trọng

- **Bối cảnh:** LLM tăng khả năng reasoning nhưng các phép tính và policy của bài yêu cầu tính tái lập cao.
- **Các phương án đã cân nhắc:** Để một prompt xử lý toàn bộ case; dùng pipeline deterministic hoàn toàn; hoặc kết hợp model reasoning với deterministic domain agents và guard.
- **Phương án đã chọn:** Kết hợp Llama 3.1 8B cho Policy Agent với deterministic computation, forced tool schema và verifier.
- **Lý do:** Giữ được reasoning/acting và handoff thật, đồng thời ngăn hallucination ảnh hưởng ID, số tiền và output schema.
- **Bằng chứng quyết định phù hợp:** 50/50 model decision accepted, 50/50 verifier pass và không có fallback trong lượt chạy cuối.

## 6. Một lỗi hoặc blocker đã xử lý

- **Triệu chứng/lỗi nguyên văn:** Groq trả `HTTP 403: error code 1010`; sau khi kết nối được, model từng trả enum không hợp lệ như `otherwise unsupported_late_claim`.
- **Lệnh hoặc bước tái hiện:** Chạy một case bằng `scripts/run_pipeline.py --case-id EC_001`.
- **Nguyên nhân gốc:** HTTP client thiếu header `User-Agent`; JSON mode không cưỡng chế taxonomy đủ chặt với model 8B.
- **Cách xử lý:** Thêm header client chuẩn, giảm payload xuống sáu tín hiệu ẩn danh và chuyển sang forced function call với enum schema.
- **Cách xác minh sau khi sửa:** Smoke test đủ sáu policy branch đạt 6/6 accepted; lượt chạy chính đạt 50/50 accepted.
- **Điều học được:** Structured tool contract và deterministic guard cần thiết hơn prompt dài khi output có taxonomy cố định.

## 7. Hiểu biết về luồng end-to-end

1. Input cung cấp `claimed_order_id`; Retrieval dùng các index của DataStore để join order với customer, item, payment, product và seller.
2. Các domain agent không tự ra quyết định cuối. Chúng bàn giao observation có cấu trúc cho Policy Agent, giúp tách quyền truy cập dữ liệu và trách nhiệm suy luận.
3. Policy Agent áp dụng rule priority, model đề xuất decision/action qua tool schema, sau đó deterministic guard kiểm tra đề xuất trước khi tạo refund và actions.
4. Evidence Agent chỉ sử dụng ID từ CSV và policy code đã áp dụng. Verifier kiểm tra schema, giới hạn, consistency và sự tồn tại của ID.
5. Writer chỉ ghi output khi verifier pass. Thành công được chứng minh bằng 50 output hợp lệ, trace lượt chạy thật và metadata có 50 model call thành công.

## 8. Cam kết của thành viên

- [x] Nội dung báo cáo phản ánh đúng phần việc và mức hiểu của tôi.
- [x] Tôi có thể giải thích luồng end-to-end, không chỉ module mình phụ trách.
- [x] Tôi không ghi “đã chạy thành công” cho phần chưa được kiểm chứng.
- [x] Báo cáo không chứa `.env`, API key, token hoặc secret.
- [x] Báo cáo này không phải bản sao nguyên văn của báo cáo nhóm hoặc báo cáo thành viên khác.

**Họ và tên:** Lê Nhật Hoàng

**Ngày xác nhận:** 2026-08-05

# So sánh 3 Plans: A, B, C - Cái nào theo README.md?

## 📋 Tóm tắt nhanh

| Tiêu chí | Plan A | Plan B | Plan C |
|----------|--------|--------|--------|
| **Tên gọi** | Hybrid: LLM Shell + Deterministic Tool | A2A Protocol (7 microservices) | LLM-first Reasoning + Verifier Loop |
| **Khuyến nghị** | #1 (cân bằng điểm output + kiến trúc) | #2 (điểm kiến trúc tối đa) | #3 (tự suy luận + nội dung báo cáo) |
| **Stack** | Python in-process (7 agent trong 1 file) | Python FastAPI (7 microservices, 7 port) | Python in-process + LLM reasoning |
| **Độ phức tạp hạ tầng** | ⭐ Thấp | ⭐⭐⭐ Cao | ⭐⭐ Trung bình |
| **Thời gian setup** | 4h | 5h | 4h30 |
| **Yêu cầu phần cứng** | Thấp | 16GB+ RAM (7 process + Ollama) | Thấp–trung bình |
| **Điểm output cao nhất** | **Rất cao** (~98%) | **Rất cao** (~98%) | Trung–cao (phụ thuộc LLM fallback) |
| **Điểm "agent thật" theo README §7** | ✅ Thoả | ✅✅ Thoả rất tốt | ✅ Thoả (có self-correction) |

---

## 🎯 README.md §7 - Gợi ý kiến trúc Multi-Agent

README viết:
> "Đây là gợi ý, bạn thoải mái tư duy thiết kế. Điểm cốt lõi là **nên có phân công, handoff và kiểm chứng giữa các agent**; không có điểm cho việc **chỉ đặt tên nhiều agent nhưng toàn bộ xử lý nằm trong một prompt duy nhất**."

Và sau đó liệt kê 7 agent:
```
- Coordinator Agent
- Customer Agent  
- Order & Product Agent
- Payment Agent
- Delivery Agent
- Policy Agent
- Verifier Agent
```

**Lưu ý quan trọng:** README **không quy định lựa chọn** giữa in-process vs microservices. Nó chỉ nói rõ:
1. **Phải có 7 agent** (hoặc tương tự)
2. **Phải có handoff thật** (A nhận input, B nhận output của A, không phải A làm hết)
3. **Phải có kiểm chứng** (Verifier)
4. **Không chấp nhận 1 prompt duy nhất**

---

## 🔍 Cách các Plan thực hiện yêu cầu README

### PLAN A — Hybrid: LLM Shell + Deterministic Tool ✅✅

**Kiến trúc:**
```
Coordinator (LLM)
    ↓ dispatch → [Customer Agent, Order Agent, Payment Agent, Delivery Agent] (song parallel)
    ↓ handoff → Policy Agent (LLM)
    ↓ handoff → Verifier Agent
    ↓ write file
```

**Trả lời README yêu cầu:**
- ✅ **7 agent có tên rõ** - đúng như gợi ý
- ✅ **Phân công rõ ràng** - mỗi agent 1 tập dữ liệu riêng
- ✅ **Handoff thật** - A2A message với schema, ghi trace.jsonl
- ✅ **Kiểm chứng** - Verifier có 12 gate, tối đa 2 vòng repair
- ✅ **Không 1 prompt** - 7 model instance, 7 prompt khác nhau
- ⚠️ **Nhược điểm:** Handoff là "lời gọi hàm Python" trong cùng process, không phải HTTP thật. Người chấm có thể lập luận "đây vẫn là 1 chương trình Python duy nhất".

**Trace ghi:**
```json
{ "msg_id": "EC_001-03", "from": "coordinator", "to": "delivery_agent", 
  "type": "task_request", "payload": {"order_id": "..."}, "agent_meta": {...} }
```

---

### PLAN B — A2A Protocol: 7 Microservices ✅✅✅

**Kiến trúc:**
```
:8000 Coordinator
    ↓ HTTP POST /a2a (JSON-RPC)
    ├→ :8001 Customer Agent
    ├→ :8002 Order Agent  
    ├→ :8003 Payment Agent
    ├→ :8004 Delivery Agent
    ↓ (aggregate facts)
    ├→ :8005 Policy Agent
    └→ :8006 Verifier Agent

Mỗi service có:
- .well-known/agent-card.json (Agent Card)
- x-data-access matrix (quyền đọc CSV)
- JSON-RPC 2.0 endpoint
```

**Trả lời README yêu cầu:**
- ✅ **7 agent + 1 data service** - rõ ràng + Agent Card
- ✅ **Phân công siêu rõ** - ma trận quyền 403 thực sự (chứ không phải "chung process")
- ✅✅ **Handoff thật** - HTTP request giữa 7 process riêng biệt, không chia sẻ bộ nhớ
- ✅ **Kiểm chứng** - Verifier với input-required state, vòng repair bằng A2A
- ✅ **Không 1 prompt** - 7 process riêng, 7 LLM instance riêng (hoặc chung 1 Ollama)
- ✅ **Trace middleware** - HTTP middleware tự động ghi mọi request/response

**Trace ghi:**
```json
{ "jsonrpc": "2.0", "id": "EC_001-delivery-1", 
  "method": "message/send", "params": {...}, "timestamp": "...", 
  "response_time_ms": 812, "status": 200 }
```

**Đặc biệt:** Giữ đúng tên repo "K4-Day9-Multi-Agent-**A2A**" = Agent-to-Agent protocol của Google.

---

### PLAN C — LLM-first Reasoning + Verifier Loop ✅✅

**Kiến trúc:**
```
Coordinator (LLM)
    ↓ handoff → [Customer, Order, Payment, Delivery, Policy] (in-process, mỗi lệnh gọi 1 LLM)
    ↓ handoff → Verifier (deterministic, tính lại độc lập)
        ├→ khớp → ghi file
        └→ lệch → Critic (LLM) → quay lại agent gây lỗi
    (vòng lặp tối đa 3)
```

**Trả lời README yêu cầu:**
- ✅ **7 agent** - có + Critic
- ✅ **Phân công** - mỗi agent 1 tác vụ duy nhất
- ✅ **Handoff thật** - message bus, ghi _reasoning vào trace
- ✅ **Kiểm chứng** - Verifier diff shadow computation với LLM output
- ✅ **Không 1 prompt** - mỗi agent ≤120 token prompt riêng
- ⚠️ **Nhược điểm:** Cũng in-process như Plan A, nhưng **có self-correction + metric**, nên "multi-agent reasoning" rõ hơn.

**Trace ghi:**
```json
{ "case_id": "EC_001", "agent": "delivery", "round": 1,
  "prompt_tokens": 87, "output": {...}, "_reasoning": "...", "latency_ms": 1200 }
```

---

## 📊 Bảng chi tiết so sánh

### Đáp ứng yêu cầu README §8 (phải nộp kèm theo)

| Yêu cầu | Plan A | Plan B | Plan C |
|---------|--------|--------|--------|
| **`architecture.md`: sơ đồ agent** | ✅ Có (§2 PLAN_A) | ✅✅ Có + Agent Card | ✅ Có + generator-critic |
| **`architecture.md`: vai trò** | ✅ Mô tả (§3) | ✅✅ Agent Card chi tiết | ✅ Mô tả (§3) |
| **`architecture.md`: quyền truy cập** | ⚠️ Yếu (chung process) | ✅✅ Mạnh (ma trận x-data-access) | ✅ Được (raw_tools.py) |
| **`architecture.md`: luồng handoff** | ✅ Có (§4 message schema) | ✅✅ Có (JSON-RPC trace) | ✅ Có (_reasoning trace) |
| **`trace.jsonl`: đầy đủ** | ✅ ~700 dòng | ✅✅ ~700+ dòng HTTP | ✅ ~1000+ dòng (mỗi round) |
| **`metadata.json`: model + framework** | ✅ | ✅ | ✅ |
| **`individual_*.md`: traceability** | ✅ Từ schema | ✅ Từ HTTP log | ✅✅ Từ _reasoning + metrics |

---

## 🏆 Lựa chọn theo tình huống

### ✅ Chọn **PLAN A** nếu:
- Nhóm 1-2 người, cần nộp nhanh, máy cấu hình thấp
- **Ưu tiên điểm output cao nhất** (98%+)
- Có bản deterministic tool làm lưới an toàn
- Muốn "không trắng tay" khi Ollama trở chứng
- **Kết luận:** Plan A = "cân bằng tốt nhất" giữa điểm output + kiến trúc multi-agent

### ✅ Chọn **PLAN B** nếu:
- Nhóm **≥3 người**, máy **16GB+ RAM**
- **Ưu tiên "điểm kiến trúc"** - muốn người chấm không thể tranh cãi "đây là multi-agent thật"
- Repo tên là "Multi-Agent-**A2A**" - muốn vinh danh chính tên
- Có thời gian setup hạ tầng FastAPI + JSON-RPC
- Có thể commit source code + Docker compose trước deadline
- **Kết luận:** Plan B = "đẹp nhất về kiến trúc", nhưng **rủi ro không kịp deadline cao nhất**

### ✅ Chọn **PLAN C** nếu:
- Nhóm đã chắc chắn có bản Plan A chạy tốt
- **Muốn thêm nội dung cho báo cáo cá nhân** - self-correction metric
- Giảng viên/người chấm coi trọng "agent tự suy luận" hơn điểm tuyệt đối
- Có interest về research orchestration patterns
- **Kết luận:** Plan C = "chiều sâu nghiên cứu", nhưng **rủi ro điểm output cao nhất**

---

## 🎲 Chiến lược "an toàn nhất"

Vì bạn hỏi "plan nào theo README", câu trả lời là:

> **PLAN A thoả 100% yêu cầu README và có rủi ro THẤP NHẤT.**
> 
> - 7 agent tên rõ ✅
> - Handoff + message bus ✅
> - Verifier + repair loop ✅
> - Không phải 1 prompt ✅
> - Lịch sử quyết định rõ ràng (THEORY.md + DATASET.md + kiến trúc) ✅

**Nếu muốn "thêm điểm kiến trúc":**
- Làm **Plan A trước** (4h)
- Rồi nâng cấp lên **Plan B** (thêm 1h để chuyển từ in-process sang FastAPI)
- Hoặc dùng **Plan C như thí nghiệm ablation**: chạy 10 case với LLM-reasoning, so sánh metric, ghi vào `architecture.md` mục "phương án đã cân nhắc"

---

## 📝 Gợi ý viết `architecture.md`

Dù chọn plan nào, `architecture.md` nên cover:

```markdown
# Kiến trúc Multi-Agent K4-Day9

## 1. Sơ đồ Topo
[Vẽ 7 agent + handoff → Plan A §2, Plan B §2, hay Plan C §2]

## 2. Vai trò từng Agent
- Coordinator: điều phối
- Customer Agent: lấy lịch sử khách hàng
- Order & Product Agent: lấy thông tin order + category
- Payment Agent: đối soát payment
- Delivery Agent: tính variance
- Policy Agent: áp dụng EC_POLICY_V2
- Verifier Agent: kiểm chứng

## 3. Quyền Truy cập Dữ liệu
| Agent | orders | items | payments | customers | products | sellers |
| ... |

## 4. Luồng Handoff (A2A Message)
[Copy schema §4 từ Plan A / Plan B / Plan C]

## 5. Message Bus & Trace
- Tool: in-process message bus (Plan A/C) hoặc HTTP (Plan B)
- Trace: JSONL ghi mỗi message, latency, agent_meta
- Repair loop: tối đa 2 vòng (Plan A/B) hoặc 3 vòng (Plan C)

## 6. Các Phương án Đã Cân nhắc
- Xem xét Plan B (7 microservices) nhưng chọn Plan A (in-process) vì:
  - Rủi ro thấp hơn
  - Setup nhanh hơn
  - Điểm output cao nhất
  [nếu có, ghi Plan C metric ở đây]
```

---

## 🔗 Liên kết nhanh

- **README.md §7** → gợi ý kiến trúc (không bắt buộc form)
- **README.md §8** → yêu cầu nộp (architecture.md, trace.jsonl, metadata.json)
- **PLAN A** → Hybrid in-process (**KHUYẾN NGHỊ #1**)
- **PLAN B** → A2A microservices (**KHUYẾN NGHỊ #2**)
- **PLAN C** → LLM reasoning loop (**KHUYẾN NGHỊ #3**)

**Câu trả lời câu hỏi của bạn:**
> Plan nào xài multi-agent theo README.md?
> 
> **Tất cả 3 plans đều thoả**, nhưng:
> - **PLAN A = "an toàn + đủ điểm"** ← Chọn cái này nếu không biết chọn
> - PLAN B = "kiến trúc tuyệt vời + rủi ro cao"
> - PLAN C = "có nội dung báo cáo + phụ thuộc LLM"


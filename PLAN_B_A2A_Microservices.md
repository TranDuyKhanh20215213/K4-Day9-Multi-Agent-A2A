# PLAN B — A2A Protocol thật: 7 microservice, Agent Card, JSON-RPC over HTTP

> **Khuyến nghị #2.** Chọn plan này nếu nhóm muốn **điểm kiến trúc tối đa** và tên repo là "Multi-Agent-**A2A**" được hiểu theo nghĩa đen là giao thức Agent2Agent của Google.
> Stack: Python 3.11 + FastAPI + Ollama local + pandas. Chạy 7 process độc lập trên 7 port.

---

## 0. Dữ liệu nền

Toàn bộ khảo sát 50 case (phân bố primary issue 10/10/8/8/8/6, 6 case không item, 21 case trùng `product_id`, giới hạn mảng không bao giờ chạm trần, 100% order có item đều reconcile) **giống hệt PLAN A §0** — đọc file `PLAN_A_Hybrid_ToolCalling.md` §0.

Logic nghiệp vụ EC_POLICY_V2 (thứ tự ưu tiên 6 nhánh, bảng suy dẫn responsible/refund/root-cause/action, quy tắc null, quy tắc evidence) **cũng giống hệt PLAN A §3.6** — Plan B không thay đổi *cái gì* được tính, chỉ thay đổi *cách các agent nói chuyện với nhau*.

---

## 1. Vì sao có plan này

Google công bố Agent2Agent (A2A) tháng 4/2025 như một open spec cho phép agent từ các framework khác nhau **discover** nhau, **delegate** task và trao đổi **artifact**. Bốn primitive: **Agent Card**, **Task**, **Message**, **Artifact**.

Điểm khác biệt so với Plan A: ở Plan A, "handoff" là lời gọi hàm trong cùng process — về bản chất người chấm vẫn có thể nói "đây là một chương trình Python có 7 hàm". Ở Plan B, handoff là **HTTP request thật giữa 7 process riêng biệt, mỗi process có model riêng, không chia sẻ bộ nhớ**. Không ai tranh cãi được rằng đây không phải multi-agent.

A2A được thiết kế **bổ sung** cho MCP chứ không thay thế: MCP là "cái cờ lê" để agent chạm vào tool/dữ liệu, A2A là "cuộc đối thoại giữa các thợ máy". Plan B dùng đúng cặp đó: mỗi agent service phơi Agent Card qua A2A và truy cập CSV qua một MCP-style data server.

---

## 2. Topology

```
                       ┌─────────────────────────────────┐
                       │  data-mcp  :9000                │
                       │  (đọc 6 CSV, phơi 8 resource)   │
                       └───────────────┬─────────────────┘
                     MCP call ─────────┼──────────────── MCP call
        ┌────────────┬────────────┬────┴──────┬─────────────┐
        ▼            ▼            ▼           ▼             ▼
  :8001 customer  :8002 order  :8003 payment  :8004 delivery
        ▲            ▲            ▲           ▲
        └────────────┴──── A2A ───┴───────────┘
                          │
              ┌───────────┴────────────┐
              │  :8000  COORDINATOR    │  (A2A client)
              └───────────┬────────────┘
                          │ A2A
              ┌───────────▼────────────┐        ┌──────────────┐
              │  :8005  POLICY         │──A2A──▶│ :8006 VERIFIER│
              └────────────────────────┘◀─repair┘──────────────┘
```

**Discovery thật:** Coordinator khởi động → GET `http://localhost:800X/.well-known/agent-card.json` cho X=1..6 → build registry động. Không hardcode tên agent trong logic (thoả nguyên tắc *Minimal Coupling* của THEORY.md §2.3).

---

## 3. Agent Card

Mỗi service phơi tại `/.well-known/agent-card.json`:

```json
{
  "protocolVersion": "0.2.0",
  "name": "delivery-agent",
  "description": "Tính delivery variance và seller handoff variance từ dữ liệu Olist",
  "url": "http://localhost:8004/a2a",
  "version": "1.0.0",
  "provider": { "organization": "K4-Team", "url": "" },
  "capabilities": { "streaming": false, "pushNotifications": false },
  "defaultInputModes": ["application/json"],
  "defaultOutputModes": ["application/json"],
  "skills": [{
    "id": "analyze_delivery",
    "name": "Delivery variance analysis",
    "description": "Nhận order_id, trả delivered_at/estimated/carrier_handoff/variance/seller_handoff_analysis",
    "tags": ["delivery", "sla", "olist"],
    "inputModes": ["application/json"],
    "outputModes": ["application/json"]
  }],
  "x-model": { "name": "qwen2.5:7b-instruct", "params_b": 7.6, "runtime": "ollama" },
  "x-data-access": ["olist_orders", "olist_order_items"]
}
```

> Trường `x-data-access` trả lời trực tiếp yêu cầu của README §8: *"architecture.md: sơ đồ agent, vai trò, **quyền truy cập** và luồng handoff"*. Mỗi agent chỉ được cấp quyền đọc đúng những bảng nó cần — Customer Agent **không** có quyền đọc `order_items`, Payment Agent **không** có quyền đọc `customers`. Đây là điểm cộng kiến trúc rõ ràng mà Plan A khó thể hiện.

**Ma trận quyền truy cập:**

| Agent | orders | order_items | payments | customers | products | sellers | translation |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| customer | R | | | R | | | |
| order-product | R | R | | | R | R | R |
| payment | | R | R | | | | |
| delivery | R | R | | | | | |
| policy | | | | | | | |
| verifier | R | R | R | R | R | R | |
| coordinator | | | | | | | |

Policy Agent **không có quyền đọc CSV** — nó chỉ suy luận trên facts nhận được. Đây là ràng buộc giúp chứng minh separation of concerns thật sự, không phải hình thức.

---

## 4. Giao thức message (JSON-RPC 2.0)

**Request** `POST /a2a`:
```json
{
  "jsonrpc": "2.0",
  "id": "EC_001-delivery-1",
  "method": "message/send",
  "params": {
    "message": {
      "role": "user",
      "messageId": "EC_001-delivery-1",
      "taskId": "EC_001",
      "parts": [{ "kind": "data", "data": { "order_id": "9b75cdaf..." } }]
    }
  }
}
```

**Response** (Task + Artifact):
```json
{
  "jsonrpc": "2.0",
  "id": "EC_001-delivery-1",
  "result": {
    "id": "EC_001",
    "status": { "state": "completed", "timestamp": "2026-08-05T13:41:02Z" },
    "artifacts": [{
      "artifactId": "delivery-analysis",
      "name": "delivery_analysis",
      "parts": [{ "kind": "data", "data": { "delivered_at": "...", "delivery_variance_hours": 87.39, "...": "..." } }]
    }]
  }
}
```

**Task state machine:** `submitted → working → completed | failed | input-required`.
Trạng thái `input-required` được dùng cho vòng repair: Verifier trả `input-required` kèm danh sách gate fail, Coordinator gửi lại cho Policy Agent với message bổ sung — đúng semantic của A2A, không phải hack.

---

## 5. Luồng chạy một case

```
1. runner.py đọc input/EC_001.json
2. POST :8000/a2a  method=message/send  taskId=EC_001
3. Coordinator discovery (cache): GET 6 agent card
4. Coordinator fan-out song song (asyncio.gather):
      POST :8001  → artifact customer_context
      POST :8002  → artifact order_entities + product_context
      POST :8003  → artifact payment_reconciliation
      POST :8004  → artifact delivery_analysis
5. Coordinator gộp 4 artifact → 1 data part "case_facts"
6. POST :8005 (policy) với case_facts
      → artifact case_assessment + root_cause + financial + actions + evidence
7. POST :8006 (verifier) với draft output đầy đủ
      → state=completed  → nhận artifact final_output
      → state=input-required → quay lại bước 6 kèm repair notes (tối đa 2 vòng)
8. Coordinator ghi output/EC_001.json
9. Mọi HTTP request/response được middleware ghi vào logging/trace.jsonl
```

Trace tự động sinh từ **HTTP middleware** chứ không phải log thủ công → trace phản ánh đúng traffic thật, không thể "vẽ" ra được. Đây là điểm mạnh khi bảo vệ báo cáo.

---

## 6. Cấu trúc file

```
services/
  common/
    a2a.py           # JSON-RPC envelope, Task, Message, Artifact, AgentCard (pydantic)
    a2a_server.py    # FastAPI factory: nhận agent card + handler -> app
    a2a_client.py    # httpx client: discover(), send_message()
    trace.py         # middleware ghi trace.jsonl
    llm.py           # Ollama client, temperature=0, format=json
  data_mcp/          # :9000  server dữ liệu, kiểm soát quyền theo x-data-access
    server.py
    store.py         # load 6 CSV (BỎ geolocation ~60MB, bài không dùng)
  customer/main.py       # :8001
  order_product/main.py  # :8002
  payment/main.py        # :8003
  delivery/main.py       # :8004
  policy/main.py         # :8005  + policy/rules.py (EC_POLICY_V2)
  verifier/main.py       # :8006  + verifier/gates.py (12 gate)
  coordinator/main.py    # :8000
runner.py            # chạy 50 case, retry, progress bar
start_all.sh         # khởi 8 process, health-check, đợi sẵn sàng
tests/
  test_agent_cards.py    # 7 card hợp lệ schema
  test_contracts.py      # output agent A khớp input agent B
  test_e2e.py            # 6 case đại diện 6 nhánh
logging/trace.jsonl, logging/metadata.json
```

---

## 7. Lộ trình (~5h — dài hơn Plan A khoảng 1h vì hạ tầng)

| Giai đoạn | Thời lượng | Nội dung | Tiêu chí xong |
|---|---|---|---|
| P0 | 45' | `common/a2a.py` + `a2a_server.py` + `a2a_client.py` | 1 agent echo chạy được, card hợp lệ |
| P1 | 30' | `data_mcp` + store + ma trận quyền | truy cập trái quyền bị từ chối 403 |
| P2 | 60' | 4 agent tầng retrieval (song song 4 người làm 4 service) | mỗi service trả artifact đúng schema |
| P3 | 45' | Coordinator + discovery + fan-out asyncio | 50 case ra case_facts đầy đủ |
| P4 | 60' | Policy service (`rules.py`) | audit cho ra đúng 10/10/8/8/8/6 |
| P5 | 40' | Verifier + vòng repair `input-required` | 0 gate fail trên 50 case |
| P6 | 40' | trace middleware, metadata, architecture.md, zip | trace.jsonl ≥ 350 dòng, zip 50 file |

**Ưu thế lớn nhất của Plan B với nhóm nhiều người:** P2 chia được cho 4 người làm song song hoàn toàn độc lập, vì contract đã chốt ở P0 dưới dạng Agent Card. Không ai phải chờ ai. Plan A thì 4 agent nằm chung 1 repo module, dễ conflict git.

---

## 8. Rủi ro & cách chặn

| Rủi ro | Xác suất | Tác động | Cách chặn |
|---|---|---|---|
| 8 process + Ollama ăn hết RAM | **Cao** | Không chạy nổi | Dùng **1 Ollama server chung** cho 7 agent (`OLLAMA_KEEP_ALIVE=30m`, 1 model nạp 1 lần), không nạp 7 model. Nêu rõ trong metadata. |
| Overhead HTTP × 50 case × 7 hop | Trung bình | Chậm | asyncio.gather ở fan-out; `httpx.AsyncClient` connection pool; cache theo order_id |
| 1 service chết giữa chừng | Trung bình | Mất case | Health-check trước khi chạy; retry 3 lần; `runner.py` ghi checkpoint, chạy lại chỉ case fail |
| Tốn thời gian hạ tầng, không kịp deadline | **Cao** | Nộp thiếu | **Bắt buộc:** hoàn thành `policy/rules.py` (logic thuần) TRƯỚC, chạy nó standalone ra 50 output làm bản backup, rồi mới ráp A2A |
| Debug khó hơn (lỗi nằm ở process khác) | Trung bình | Tốn giờ | Trace middleware + `taskId` xuyên suốt để grep 1 case ra 14 dòng |

> **Điều kiện tiên quyết để chọn Plan B:** nhóm ≥3 người và máy ≥16GB RAM. Nếu làm 1 mình hoặc máy yếu, Plan A an toàn hơn nhiều.

---

## 9. Điểm mơ hồ của đề

Ba điểm mơ hồ (`category_names` PT/EN, `seller_handoff_analysis` cho order canceled, công thức `confidence`) xử lý **y hệt PLAN A §8**. Ở Plan B, cả ba được đặt trong `services/policy/rules.py` như hằng số cấu hình, đổi 1 chỗ, restart 1 service.

---

## 10. So với Plan A

| Tiêu chí | Plan A | Plan B |
|---|---|---|
| Độ chính xác output | Rất cao | Rất cao (logic giống hệt) |
| Sức thuyết phục "đây là multi-agent thật" | Khá | **Rất cao** |
| Thể hiện "quyền truy cập" theo README §8 | Yếu (chung process) | **Mạnh (ma trận + 403 thật)** |
| Chia việc cho nhóm | Trung bình | **Rất tốt** |
| Thời gian setup | ~4h | ~5h |
| Rủi ro không kịp deadline | Thấp | **Trung bình–cao** |
| Yêu cầu phần cứng | Thấp | 16GB RAM+ |

**Kết luận:** Plan B là plan "đẹp" nhất về mặt kiến trúc và trả lời trực tiếp tên bài "A2A". Chọn nó **chỉ khi** đã có `policy/rules.py` chạy được standalone làm lưới an toàn.

---

## Sources

- [Google A2A Protocol: How Agent-to-Agent Coordination Works — Atlan](https://atlan.com/know/google-a2a-protocol/)
- [Google's Agent2Agent Protocol Explained — Galileo](https://galileo.ai/blog/google-agent2agent-a2a-protocol-guide)
- [What Is the A2A Protocol? How AI Agents Delegate to Each Other — MindStudio](https://www.mindstudio.ai/blog/what-is-a2a-agent-to-agent-protocol)
- [From Multi-Agent Systems and the Semantic Web to Agentic AI (arXiv 2507.10644)](https://arxiv.org/pdf/2507.10644)
- [Security Threat Modeling for Emerging AI-Agent Protocols: MCP, A2A, Agora, ANP (arXiv 2602.11327)](https://arxiv.org/pdf/2602.11327)

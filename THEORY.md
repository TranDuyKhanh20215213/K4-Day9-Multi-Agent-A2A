# Multi-Agent System Design - Lý thuyết và Thực hành

## 1. Nguyên tắc cơ bản của Multi-Agent Design

### 1.1 Các khái niệm chính

**Agent (tác nhân):** Một thành phần độc lập có khả năng:
- Nhận thông tin đầu vào (input)
- Xử lý theo logic riêng
- Tạo ra đầu ra (output)
- Giao tiếp với các agent khác

**Multi-Agent System (MAS):** Tập hợp nhiều agent làm việc cùng nhau để đạt mục tiêu chung thông qua:
- Phân chia công việc (specialization)
- Giao tiếp và trao đổi thông tin (communication)
- Điều phối hoạt động (coordination)

---

## 2. Các nguyên tắc thiết kế quan trọng

### 2.1 **Separation of Concerns (Tách rời mối quan tâm)**
- Mỗi agent chỉ xử lý **một domain dữ liệu** hoặc **một công việc cụ thể**
- Không để agent xử lý nhiều vấn đề => dễ test, dễ debug, dễ bảo trì
- Khi requirements thay đổi, chỉ cần sửa agent tương ứng

**Ví dụ trong bài toán:**
- Order Agent: chỉ xử lý order metadata
- Payment Agent: chỉ xử lý payment rows
- Delivery Agent: chỉ xử lý timing data

### 2.2 **Clear Contracts (Hợp đồng rõ ràng)**
- Mỗi agent phải rõ ràng:
  - **Input schema**: Dữ liệu nhận vào định dạng gì?
  - **Output schema**: Trả về dữ liệu như thế nào?
  - **Error handling**: Xử lý lỗi thế nào?
  - **Dependencies**: Phụ thuộc vào agent nào?
  
**Tránh:** Misalignment giữa output của agent A và input của agent B

### 2.3 **Minimal Coupling (Liên kết tối thiểu)**
- Agent không nên phụ thuộc quá nhiều vào nhau
- Sử dụng **standardized data formats** (JSON, CSV)
- Tránh hard-code tên agent hoặc cấu trúc cụ thể của agent khác

### 2.4 **Layering (Phân tầng)**
- **Data Retrieval Layer**: Agent lấy dữ liệu từ source
- **Processing Layer**: Agent xử lý logic
- **Decision Layer**: Agent đưa ra quyết định dựa trên rules
- **Verification Layer**: Agent kiểm chứng kết quả

Không nên đặt tất cả trong một agent duy nhất.

### 2.5 **Deterministic & Reproducible (Xác định và có thể tái hiện)**
- Cho cùng input, output phải giống nhau
- Không dùng random, time-based logic, ngoại trừ timestamp từ dữ liệu
- **Lý do:** Dễ test, dễ debug, dễ kiểm chứng kết quả

---

## 3. Các điều cần chú ý khi thiết kế

### 3.1 **Agent Communication Pattern**
Chọn một trong các mô hình:

| Mô hình | Miêu tả | Ưu điểm | Nhược điểm |
|--------|---------|--------|-----------|
| **Sequential (Tuần tự)** | A → B → C → D (hàng đợi) | Dễ kiểm soát, dễ debug | Chậm, không song song |
| **Hierarchical (Phân cấp)** | Coordinator điều phối, agents báo cáo | Rõ ràng, có trung tâm | Coordinator là bottleneck |
| **Pipeline (Đường ống)** | A chuyển output cho B, B cho C | Tự động, hiệu quả | Cứng nhắc, khó sửa đổi |
| **Pub-Sub (Đăng ký-Công bố)** | Agents lắng nghe events | Linh hoạt, loosely coupled | Khó debug, khó track flow |

**Khuyến cáo:** Cho bài toán này, **Hierarchical + Sequential** là tốt nhất vì:
- Có một Coordinator quản lý luồng
- Các agent chạy tuần tự (dễ debug)
- Dễ track evidence và bằng chứng

### 3.2 **Data Validation at Each Step**
- Mỗi agent phải **validate input** trước xử lý
  - Kiểm tra format, type, null values
  - Raise error rõ ràng nếu invalid
- Mỗi agent phải **validate output** trước gửi cho agent tiếp theo
  - Đảm bảo output đúng schema
  - Có traceability (từ đâu đến đâu dữ liệu)

### 3.3 **Error Handling Strategy**
Quyết định khi gặp lỗi:

| Chiến lược | Khi nào dùng | Ví dụ |
|-----------|-------------|-------|
| **Fail Fast** | Lỗi dừng ngay, không tiếp tục | Missing order data → báo lỗi |
| **Fallback/Default** | Dùng giá trị mặc định, tiếp tục | Không tìm thấy khách hàng history → dùng null |
| **Partial Success** | Xử lý được bao nhiêu là bao nhiêu | 5/10 payments reconcile → note và tiếp tục |
| **Retry with Backoff** | Thử lại với delay | Network timeout → thử lại |

**Cho bài toán:** Dùng **Fail Fast** cho dữ liệu critical (order ID, amount), **Fallback** cho optional data (customer history)

### 3.4 **Traceability & Audit Trail**
- Mỗi decision phải có **evidence** trỏ lại source data
- Log **why** một decision được đưa ra, không chỉ **what**
- Example: "Refund 50 BRL vì item price là 50 BRL từ order_items[0].price"

Không chỉ: "Refund 50 BRL"

### 3.5 **Test at Each Agent Boundary**
- Test output của agent A có match input của agent B không
- Test edge cases: null, empty array, extreme values
- Test với dữ liệu thực tế (không chỉ happy path)

---

## 4. Quy trình thiết kế Multi-Agent (High-level)

### Bước 1: **Analyze the Problem**
- Xác định **domain/tasks** cần giải quyết
- Chia nhỏ thành các **sub-problems** độc lập
- Xác định **data dependencies**: Task nào cần output của task nào?

**Ví dụ:**
- Task 1: Lấy order data
- Task 2: Tính delivery variance (cần Task 1)
- Task 3: Xác định responsible party (cần Task 1, 2, 4)

### Bước 2: **Design Agent Topology**
- Vẽ diagram: Agents và connections
- Quyết định **communication pattern** (sequential, hierarchical, ...)
- Xác định **orchestrator/coordinator** nếu cần

**Ví dụ:**
```
[Input Case]
    ↓
[Coordinator Agent]
    ├─→ [Customer Agent] ──→ customer context
    ├─→ [Order Agent] ──→ order entities
    ├─→ [Payment Agent] ──→ reconciliation
    ├─→ [Delivery Agent] ──→ timing analysis
    ├─→ [Policy Agent] ──→ business logic
    └─→ [Verifier Agent] ──→ validation
    ↓
[Output]
```

### Bước 3: **Define Agent Contracts**
Cho mỗi agent, viết rõ:
- **Name & Purpose**: Cái tên có ý nghĩa, tác vụ cụ thể
- **Input Schema**: JSON schema của input
- **Output Schema**: JSON schema của output
- **Error Cases**: Khi nào agent fail?
- **Dependencies**: Cần dữ liệu từ agent nào?

**Template:**
```markdown
## Agent: [Name]
### Purpose
[Tác vụ 1-2 dòng]

### Input
```json
{
  "order_id": "string",
  "customer_id": "string"
}
```

### Output
```json
{
  "customer_unique_id": "string",
  "order_count": "integer",
  "orders": ["string"]
}
```

### Error Handling
- Missing customer_id → Fail
- No orders found → Return empty array

### Dependencies
- None (data fetcher)
```

### Bước 4: **Implement in Phases**
1. **Phase 1:** Implement agents cơ bản (data retrieval)
2. **Phase 2:** Implement processing agents
3. **Phase 3:** Implement decision logic agents
4. **Phase 4:** Implement verification & validation

Test sau mỗi phase trước khi sang phase tiếp theo.

### Bước 5: **Integration & Orchestration**
- Implement Coordinator Agent
- Orchestrate calls giữa các agents
- Handle handoff: A → B → C → ...
- Aggregate outputs

### Bước 6: **Testing & Validation**
- Unit test từng agent độc lập
- Integration test: A→B→C sequence
- End-to-end test với real data
- Edge case testing

### Bước 7: **Monitoring & Debugging**
- Log mỗi agent execution
- Track input/output ở mỗi stage
- Trace lineage: dữ liệu này từ đâu?

---

## 5. Áp dụng cụ thể cho bài toán Dispute Resolution

### 5.1 **Why Multi-Agent for This Problem?**

**Lý do cần multi-agent:**
1. **Different data domains**: Order, Payment, Delivery, Customer, Product → mỗi agent chuyên một domain
2. **Different logic types**: Data retrieval vs calculation vs business rules vs validation
3. **Parallel processing possibility**: Có thể fetch customer history, orders, payments song song
4. **Maintainability**: Khi policy thay đổi, chỉ update Policy Agent
5. **Testability**: Test từng agent độc lập, dễ xác định lỗi ở đâu

### 5.2 **Agent Topology cho Bài Toán Này**

```
┌──────────────────────────────────────────────────────┐
│            COORDINATOR AGENT                         │
│  (Receives case, orchestrates, assembles output)     │
└──────────────────────────────────────────────────────┘
        │
        ├─→ [CUSTOMER AGENT]
        │   - Fetch customer by customer_id
        │   - Get customer_unique_id
        │   - Retrieve all orders by customer_unique_id
        │   - Output: customer context, related order IDs
        │
        ├─→ [ORDER & PRODUCT AGENT]
        │   - Fetch order details
        │   - Get all order_items
        │   - Get seller info for each item
        │   - Get product info and categories
        │   - Output: affected entities, product context
        │
        ├─→ [PAYMENT AGENT]
        │   - Fetch all payment rows for order
        │   - Sum total payment
        │   - Calculate expected total (items + freight)
        │   - Reconcile: difference <= 0.10 BRL?
        │   - Output: payment reconciliation data
        │
        ├─→ [DELIVERY AGENT]
        │   - Get estimated delivery date
        │   - Get actual delivery date
        │   - Get carrier handoff date
        │   - Get shipping_limit_date from each seller
        │   - Calculate variance hours
        │   - Determine who was late (seller or logistics)
        │   - Output: delivery analysis with late flags
        │
        ├─→ [POLICY AGENT]
        │   - Apply EC_POLICY_V2 rules
        │   - Determine primary_issue based on conditions
        │   - Add secondary_issues in order
        │   - Determine responsible_party
        │   - Calculate recommended_refund
        │   - Generate resolution_actions
        │   - Output: case assessment, financial resolution
        │
        └─→ [VERIFIER AGENT]
            - Validate output schema
            - Check array limits (max 5 orders, etc)
            - Validate evidence_ids format
            - Check for nulls, type correctness
            - Verify decimal precision (2 places)
            - Output: corrected JSON or error report
        │
        ↓
┌──────────────────────────────────────────────────────┐
│         WRITE OUTPUT TO FILE                          │
│  output/EC_00X.json                                  │
└──────────────────────────────────────────────────────┘
```

### 5.3 **Handoff Flow in This Problem**

```
1. COORDINATOR receives EC_001.json
   └─ extracts: case_id, claimed_order_id, investigation_scope

2. COORDINATOR calls CUSTOMER AGENT
   Input: claimed_order_id
   └─ Output: customer_unique_id, all related order IDs

3. COORDINATOR calls ORDER AGENT
   Input: claimed_order_id
   └─ Output: order details, all items, all sellers, product categories

4. COORDINATOR calls PAYMENT AGENT (parallel possible)
   Input: claimed_order_id
   └─ Output: payment totals, reconciliation status, payment types

5. COORDINATOR calls DELIVERY AGENT (parallel possible)
   Input: claimed_order_id + order data from step 3
   └─ Output: delivery variance, late handoff info

6. COORDINATOR aggregates outputs from steps 2-5
   └─ passes to POLICY AGENT

7. COORDINATOR calls POLICY AGENT
   Input: all analysis from previous steps
   └─ Output: primary issue, secondary issues, responsibility, refund, actions

8. COORDINATOR calls VERIFIER AGENT
   Input: policy output
   └─ Output: validated JSON or error

9. COORDINATOR writes output/EC_001.json
```

### 5.4 **Key Design Decisions for This Problem**

#### Decision 1: Sequential vs Parallel Execution
- **Current:** Sequential (easier to debug, consistent state)
- **Alternative:** Parallel (steps 4-5 can run together)
- **Recommendation:** Start sequential, then optimize to parallel if needed

#### Decision 2: Error Handling Strategy
| Agent | Error Type | Action |
|-------|-----------|--------|
| Customer | Order not found | Fail (no case to investigate) |
| Order | No items | Continue (valid but empty case) |
| Payment | No payments | Continue (may be unpaid) |
| Delivery | Missing dates | Use null, continue |
| Policy | Invalid data for rules | Fail (can't apply policy) |
| Verifier | Schema error | Fail (mark as invalid) |

#### Decision 3: Evidence Lineage
Mỗi output field phải traceable:
```json
"recommended_refund_brl": 18.27,
"evidence_ids": [
  "order:XXXXX",
  "item:XXXXX:1",
  "payment:XXXXX:1",
  "payment:XXXXX:2",
  "seller:YYYYY",
  "policy:SELLER_HANDOFF_AFTER_LIMIT"
]
```

#### Decision 4: Null Handling
- **Order without items**: All monetary fields → null
- **Missing dates**: timestamp → null
- **No related orders**: empty array []
- **No late handoff**: empty array []

---

## 6. Best Practices

### 6.1 **Logging & Debugging**
```
Log mỗi agent execution:
- INPUT: [what data received]
- PROCESSING: [key steps, important decisions]
- OUTPUT: [what data generated]
- STATUS: [success/fail + reason]

Example:
[CUSTOMER AGENT] INPUT: order_id=1234567890
[CUSTOMER AGENT] PROCESSING: Looking up customer by order_id
[CUSTOMER AGENT] FOUND: customer_id=5678, customer_unique_id=abc123xyz
[CUSTOMER AGENT] PROCESSING: Searching for related orders by customer_unique_id
[CUSTOMER AGENT] FOUND: 5 related orders [5678901, 5678902, ...]
[CUSTOMER AGENT] OUTPUT: ✓ Success
```

### 6.2 **Data Validation Checklist**
Mỗi agent phải check:
- [ ] Input exists? (not null/empty)
- [ ] Input format correct? (type matching)
- [ ] Required fields present?
- [ ] Output matches schema?
- [ ] No unexpected nulls?
- [ ] Numbers have correct decimal places?
- [ ] Arrays don't exceed limits?

### 6.3 **Testing Strategy**
1. **Unit Test:** Test agent in isolation
   ```python
   test_customer_agent_with_known_order()
   test_payment_agent_with_split_payment()
   test_policy_agent_with_late_delivery()
   ```

2. **Integration Test:** Test agent chains
   ```python
   test_coordinator_full_flow_late_delivery()
   test_coordinator_full_flow_canceled_order()
   test_coordinator_full_flow_edge_case_empty_items()
   ```

3. **End-to-End Test:** Test with real cases
   ```python
   run_all_50_cases()
   validate_all_outputs_against_schema()
   ```

### 6.4 **Documentation**
Mỗi agent cần doc:
- Purpose (1-2 sentences)
- Input schema
- Output schema
- Business logic (algorithms, formulas)
- Error cases
- Example input/output

---

## 7. Common Pitfalls & How to Avoid

| Pitfall | Triệu chứng | Cách tránh |
|---------|-----------|----------|
| **Monolithic agent** | One agent does everything | Break into smaller agents, each with single responsibility |
| **Poor contracts** | Output A ≠ Input B | Document schema clearly, validate at boundaries |
| **No error handling** | Fails silently or crashes | Define error cases, log explicitly |
| **Hard-coded values** | Can't handle variations | Use configuration, parameterize logic |
| **No traceability** | Can't explain why result X | Log decision path, track evidence lineage |
| **Insufficient testing** | Works in one case, fails in another | Test edge cases, use real data |
| **Tight coupling** | Changing one agent breaks another | Use standardized formats, minimize dependencies |
| **Race conditions** | Parallel execution causes bugs | Ensure deterministic logic, use locks if parallel |

---

## 8. Summary: Design Checklist

Trước khi implement:

- [ ] **Analyze:** Xác định domains/tasks cần giải quyết
- [ ] **Visualize:** Vẽ agent topology + data flow
- [ ] **Contract:** Viết rõ input/output schema cho mỗi agent
- [ ] **Communication:** Chọn pattern (sequential, hierarchical, ...)
- [ ] **Error handling:** Định nghĩa behavior khi lỗi
- [ ] **Testing plan:** Viết test cho từng agent
- [ ] **Logging:** Thiết kế logging structure
- [ ] **Documentation:** Doc mỗi agent purpose + usage
- [ ] **Validation:** Define constraints (array limits, decimal places, ...)

Thực hiện từng bước này sẽ giảm 80% bugs và make system dễ maintain.


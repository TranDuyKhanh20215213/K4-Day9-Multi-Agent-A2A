# Architecture Diagram & Handoff Flow (K4 Multi-Agent System)

Sơ đồ dưới đây mô tả kiến trúc của các Agent, vai trò, quyền truy cập dữ liệu thông qua MCP Server, và luồng trao đổi thông tin (handoff) để giải quyết 50 case tranh chấp Olist.

## Sơ đồ Kiến trúc (Agent Architecture)

```mermaid
graph TD
    %% Define external inputs/outputs
    INPUT[Input JSON Files] -->|Extract claimed_order_id| COORD
    FINAL[Final Output JSON]
    
    %% Define MCP Server and Data
    subgraph DATA_LAYER [Data Access Layer]
        MCP[MCP Server]
        CSV[(Olist 9 CSVs)]
        MCP -->|Pandas Queries| CSV
    end

    %% Define Agent Network (LangGraph)
    subgraph AGENT_NETWORK [LangGraph Multi-Agent Workflow]
        COORD(Coordinator Agent)
        
        %% Specialized Agents
        ORDER(Order & Product Agent)
        CUST(Customer Agent)
        PAY(Payment Agent)
        DELIV(Delivery Agent)
        
        %% Decision & Validation
        POL(Policy Agent)
        VERIF(Verifier Agent)
        
        %% Coordinator routing
        COORD -->|Handoff: order_id| ORDER
        COORD -->|Handoff: customer_id| CUST
        COORD -->|Handoff: order_id| PAY
        COORD -->|Handoff: order_id| DELIV
        
        %% Agents returning facts
        ORDER -->|Facts: items, products| POL
        CUST -->|Facts: history, repeat_customer| POL
        PAY -->|Facts: split_payment, totals| POL
        DELIV -->|Facts: handoff_delay, delivery_variance| POL
        
        %% Policy to Verifier
        POL -->|Draft JSON Output| VERIF
        VERIF -->|Validation Failed| POL
    end
    
    %% Output
    VERIF -->|Validation Passed| FINAL

    %% Connections to MCP Server
    ORDER -.->|Tool: fetch_order| MCP
    CUST -.->|Tool: fetch_customer_history| MCP
    PAY -.->|Tool: fetch_payment_reconciliation| MCP
    DELIV -.->|Tool: fetch_delivery_timelines| MCP
```

## Vai Trò, Quyền Truy Cập và Handoff

| Tên Agent           | Vai trò                                                                                | Quyền truy cập (Tools qua MCP) | Đầu vào (Nhận từ ai)                   | Đầu ra (Handoff cho ai)                                                  |
| ---------------------| ----------------------------------------------------------------------------------------| --------------------------------| ----------------------------------------| --------------------------------------------------------------------------|
| **Coordinator**     | Đọc file đầu vào, phân rã công việc.                                                   | Không                          | `input/EC_XXX.json`                    | Giao task cho 4 Agent chuyên trách (Order, Customer, Payment, Delivery). |
| **Order & Product** | Trích xuất toàn bộ items, sellers, products, categories.                               | `fetch_order_context`          | `claimed_order_id` (từ Coordinator)    | Facts về order/items/sellers -> cho Policy Agent                         |
| **Customer**        | Kiểm tra lịch sử khách hàng để tìm `repeat_customer`.                                  | `fetch_customer_history`       | `customer_id` (từ Coordinator)         | Facts về customer history -> cho Policy Agent                            |
| **Payment**         | Cộng tổng payments, đối chiếu với items + freight.                                     | `fetch_payment_reconciliation` | `claimed_order_id` (từ Coordinator)    | Facts về thanh toán, chênh lệch -> cho Policy Agent                      |
| **Delivery**        | Kiểm tra deadline vận chuyển của seller và carrier.                                    | `fetch_delivery_timelines`     | `claimed_order_id` (từ Coordinator)    | Facts về thời gian giao hàng -> cho Policy Agent                         |
| **Policy**          | Tổng hợp Facts, áp dụng `EC_POLICY_V2`, quyết định `primary_issue`, action, hoàn tiền. | Không (chỉ nhận Facts)         | Toàn bộ Facts từ 4 Agent chuyên trách. | Draft JSON output -> cho Verifier Agent                                  |
| **Verifier**        | Kiểm tra Schema, độ tin cậy của Evidence ID, giới hạn mảng (max 5 order, 3 seller...). | Không                          | Draft JSON (từ Policy)                 | File `output/EC_XXX.json` cuối cùng (hoặc lỗi để Policy sửa).            |

## Luồng Handoff chi tiết
1. **Khởi tạo:** `Coordinator` đọc ticket, gọi 4 agent chuyên biệt để thu thập bằng chứng.
2. **Giai đoạn thu thập:** Các agent (Order, Customer, Payment, Delivery) gọi tới *MCP Server* để trích xuất dữ liệu trực tiếp từ CSV dựa vào ID, đảm bảo không bị ảo giác (hallucination).
3. **Giai đoạn đối chiếu:** Các agent gửi *Bằng chứng (Facts)* + *Evidence IDs* về một State chung.
4. **Giai đoạn phán xử:** `Policy Agent` đọc toàn bộ bằng chứng, bám sát các luồng luật của hệ thống (ví dụ: `canceled_order_paid` ưu tiên hàng đầu, sau đó mới tới `late_delivery_seller`...) để chốt kết quả giải quyết tranh chấp.
5. **Giai đoạn kiểm thử:** `Verifier Agent` chạy chốt chặn cuối, đảm bảo không có mảng dữ liệu nào vượt quá số lượng cho phép, evidence format đúng chuẩn (`order:<id>`, `policy:<rule>`), sau đó mới xuất file.

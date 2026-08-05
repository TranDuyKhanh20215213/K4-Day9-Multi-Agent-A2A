"""K4 Day09 — Multi-Agent E-commerce Dispute Resolution (Plan A: Hybrid Tool Calling).

Tầng trách nhiệm:
  LLM  -> điều phối, chọn tool, chọn nhãn (label), critique
  Tool -> đọc CSV, số học, timestamp, so sánh ngưỡng

Nguyên tắc: LLM không bao giờ tự tính một con số xuất hiện trong output JSON.
"""

__version__ = "1.0.0"

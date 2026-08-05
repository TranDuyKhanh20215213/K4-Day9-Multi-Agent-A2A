"""Cấu hình toàn cục cho hệ multi-agent EC_POLICY_V2 (Plan A - Hybrid Tool Calling)."""
from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------- paths
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
INPUT_DIR = ROOT_DIR / "input"
OUTPUT_DIR = ROOT_DIR / "output"
BASELINE_DIR = ROOT_DIR / "output_baseline"
LOG_DIR = ROOT_DIR / "logging"
TRACE_PATH = LOG_DIR / "trace.jsonl"
METADATA_PATH = LOG_DIR / "metadata.json"

# ---------------------------------------------------------------- model
# Tên model PHẢI khai báo trong source (README §9.4), không đặt trong .env.
MODEL_NAME = "qwen2.5:7b-instruct"
MODEL_PARAMS_B = 7.6                      # < 10B theo ràng buộc đề bài
MODEL_PROVIDER = "ollama"
FRAMEWORK = "custom in-process A2A message bus (Python 3.11)"

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
TEMPERATURE = 0.0
SEED = 42
NUM_PREDICT = 256                          # output LLM luôn ngắn (label/plan JSON)
LLM_TIMEOUT_S = float(os.getenv("LLM_TIMEOUT_S", "180"))
LLM_MAX_RETRY = 2

# ---------------------------------------------------------------- policy
POLICY_VERSION = "EC_POLICY_V2"
CURRENCY = "BRL"
RECONCILE_TOLERANCE_BRL = 0.10

# §8(a) — chốt: xuất category tiếng Bồ Đào Nha (giá trị thô từ olist_products_dataset.csv).
# Có thể đổi thành "en" để dùng product_category_name_translation.csv (tiếng Anh).
CATEGORY_LANG = "pt"

# §8(b) — tính seller_handoff_analysis bất cứ khi nào order có item row.
SELLER_HANDOFF_WHEN_ITEMS_EXIST = True

# §8(c) — confidence là hằng số theo nhánh policy (deterministic, giải thích được).
CONFIDENCE_BY_ISSUE = {
    "canceled_order_paid": 0.95,
    "unavailable_order_paid": 0.95,
    "late_delivery_seller": 0.92,
    "late_delivery_logistics": 0.90,
    "valid_split_payment": 0.88,
    "unsupported_late_claim": 0.85,
}

# ---------------------------------------------------------------- limits (README §6)
LIMITS = {
    "order_ids": 5,
    "item_ids": 5,
    "seller_ids": 3,
    "payment_ids": 5,
    "related_order_ids": 5,
    "product_ids": 5,
    "category_names": 5,
    "ranked_causes": 3,
    "responsible_parties": 3,
    "evidence_ids": 20,
    "resolution_actions": 5,
    "seller_handoff_analysis": 3,   # bám theo trần 3 seller
    "payment_types": 5,
}

# ---------------------------------------------------------------- runtime
LLM_ENABLED = True          # có thể override bằng CLI --no-llm
TIER1_PARALLEL = True       # fan-out song song 4 agent tầng 1
STRICT_LLM = False          # True = không fallback deterministic khi LLM lỗi
TS_FORMAT = "%Y-%m-%d %H:%M:%S"

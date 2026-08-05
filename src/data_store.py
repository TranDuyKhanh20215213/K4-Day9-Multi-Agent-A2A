"""Singleton data store: load 1 lần, index sẵn bằng dict.

Cố tình KHÔNG load:
  - olist_geolocation_dataset.csv (~60MB, bài không dùng)
  - olist_order_reviews_dataset.csv (không có field nào trong output schema)

Mọi cột đọc dưới dạng str để timestamp giữ NGUYÊN VĂN chuỗi trong CSV
(README §6: "Các timestamp giữ nguyên định dạng trong CSV").
Chỉ price / freight_value / payment_value được ép float khi cần tính.
"""
from __future__ import annotations

import csv
import threading
from typing import Any, Dict, List, Optional

from .config import CATEGORY_LANG, DATA_DIR

_LOCK = threading.Lock()
_STORE: Optional["DataStore"] = None


def _clean(v: Optional[str]) -> Optional[str]:
    """Chuẩn hoá 1 ô CSV: strip BOM/space, chuỗi rỗng -> None."""
    if v is None:
        return None
    v = v.strip().strip('"').strip()
    return v or None


def _read_csv(path) -> List[Dict[str, Optional[str]]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = []
        for raw in reader:
            rows.append({(_clean(k) or k): _clean(v) for k, v in raw.items()})
        return rows


def _to_float(v: Optional[str]) -> float:
    return 0.0 if v is None else float(v)


class DataStore:
    """Toàn bộ index cần thiết cho 50 case, dựng 1 lần."""

    def __init__(self) -> None:
        # ---- orders -------------------------------------------------
        self.orders: Dict[str, Dict[str, Any]] = {}
        for r in _read_csv(DATA_DIR / "olist_orders_dataset.csv"):
            self.orders[r["order_id"]] = r

        # ---- customers ----------------------------------------------
        self.customers: Dict[str, Dict[str, Any]] = {}
        for r in _read_csv(DATA_DIR / "olist_customers_dataset.csv"):
            self.customers[r["customer_id"]] = r

        # customer_unique_id -> [order_id...] sắp theo purchase timestamp tăng dần
        self.orders_by_unique_customer: Dict[str, List[str]] = {}
        for oid, o in self.orders.items():
            cust = self.customers.get(o.get("customer_id") or "")
            if not cust:
                continue
            uid = cust.get("customer_unique_id")
            if not uid:
                continue
            self.orders_by_unique_customer.setdefault(uid, []).append(oid)
        for uid, oids in self.orders_by_unique_customer.items():
            oids.sort(
                key=lambda x: (
                    self.orders[x].get("order_purchase_timestamp") or "",
                    x,
                )
            )

        # ---- order items --------------------------------------------
        self.items_by_order: Dict[str, List[Dict[str, Any]]] = {}
        for r in _read_csv(DATA_DIR / "olist_order_items_dataset.csv"):
            r["_order_item_id_int"] = int(r["order_item_id"])
            r["_price"] = _to_float(r.get("price"))
            r["_freight"] = _to_float(r.get("freight_value"))
            self.items_by_order.setdefault(r["order_id"], []).append(r)
        for rows in self.items_by_order.values():
            rows.sort(key=lambda x: x["_order_item_id_int"])

        # ---- payments -------------------------------------------------
        self.payments_by_order: Dict[str, List[Dict[str, Any]]] = {}
        for r in _read_csv(DATA_DIR / "olist_order_payments_dataset.csv"):
            r["_seq_int"] = int(r["payment_sequential"])
            r["_value"] = _to_float(r.get("payment_value"))
            self.payments_by_order.setdefault(r["order_id"], []).append(r)
        for rows in self.payments_by_order.values():
            rows.sort(key=lambda x: x["_seq_int"])

        # ---- products / category translation ---------------------------
        self.product_category_pt: Dict[str, Optional[str]] = {}
        for r in _read_csv(DATA_DIR / "olist_products_dataset.csv"):
            self.product_category_pt[r["product_id"]] = r.get("product_category_name")

        self.category_pt_to_en: Dict[str, str] = {}
        for r in _read_csv(DATA_DIR / "product_category_name_translation.csv"):
            pt = r.get("product_category_name")
            en = r.get("product_category_name_english")
            if pt and en:
                self.category_pt_to_en[pt] = en

        # ---- sellers ---------------------------------------------------
        self.sellers: set = {
            r["seller_id"] for r in _read_csv(DATA_DIR / "olist_sellers_dataset.csv")
        }

    # ------------------------------------------------------------------
    def category_of(self, product_id: str) -> Optional[str]:
        """Trả category theo CATEGORY_LANG; thiếu bản dịch thì rơi về giá trị PT gốc."""
        pt = self.product_category_pt.get(product_id)
        if pt is None:
            return None
        if CATEGORY_LANG == "en":
            return self.category_pt_to_en.get(pt, pt)
        return pt

    def has_order(self, order_id: str) -> bool:
        return order_id in self.orders

    def has_seller(self, seller_id: str) -> bool:
        return seller_id in self.sellers


def get_store() -> DataStore:
    """Singleton thread-safe."""
    global _STORE
    if _STORE is None:
        with _LOCK:
            if _STORE is None:
                _STORE = DataStore()
    return _STORE

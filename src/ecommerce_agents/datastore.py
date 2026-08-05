from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from typing import DefaultDict


class DataStore:
    """Loads Olist CSV files once and exposes order-centric lookup helpers."""

    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.orders = self._read_csv("olist_orders_dataset.csv")
        self.customers = self._read_csv("olist_customers_dataset.csv")
        self.items = self._read_csv("olist_order_items_dataset.csv")
        self.payments = self._read_csv("olist_order_payments_dataset.csv")
        self.products = self._read_csv("olist_products_dataset.csv")
        self.sellers = self._read_csv("olist_sellers_dataset.csv")
        self.category_translations = self._read_csv("product_category_name_translation.csv")

        self.orders_by_id = {row["order_id"]: row for row in self.orders}
        self.customers_by_id = {row["customer_id"]: row for row in self.customers}
        self.products_by_id = {row["product_id"]: row for row in self.products}
        self.sellers_by_id = {row["seller_id"]: row for row in self.sellers}
        self.category_translation_by_name = {
            row["product_category_name"]: row.get("product_category_name_english", "")
            for row in self.category_translations
        }

        self.items_by_order_id = self._group_by(self.items, "order_id")
        self.payments_by_order_id = self._group_by(self.payments, "order_id")
        self.orders_by_customer_unique_id = self._index_orders_by_customer_unique_id()

    def _read_csv(self, filename: str) -> list[dict[str, str]]:
        path = self.data_dir / filename
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))

    @staticmethod
    def _group_by(rows: list[dict[str, str]], column: str) -> DefaultDict[str, list[dict[str, str]]]:
        grouped: DefaultDict[str, list[dict[str, str]]] = defaultdict(list)
        for row in rows:
            grouped[row[column]].append(row)
        return grouped

    def _index_orders_by_customer_unique_id(self) -> DefaultDict[str, list[dict[str, str]]]:
        grouped: DefaultDict[str, list[dict[str, str]]] = defaultdict(list)
        for order in self.orders:
            customer = self.customers_by_id.get(order.get("customer_id", ""))
            if not customer:
                continue
            grouped[customer.get("customer_unique_id", "")].append(order)
        return grouped

    def get_order_bundle(self, order_id: str) -> dict:
        order = self.orders_by_id.get(order_id)
        items = list(self.items_by_order_id.get(order_id, []))
        payments = list(self.payments_by_order_id.get(order_id, []))
        customer = self.customers_by_id.get(order.get("customer_id", "")) if order else None
        return {
            "order_id": order_id,
            "order": order,
            "customer": customer,
            "items": items,
            "payments": payments,
        }

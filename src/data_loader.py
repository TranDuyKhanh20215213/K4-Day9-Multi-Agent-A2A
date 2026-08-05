import os
import pandas as pd
from typing import Dict, Any

class OlistDataLoader:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.load_data()
        
    def load_data(self):
        self.orders = pd.read_csv(os.path.join(self.data_dir, 'olist_orders_dataset.csv'))
        self.order_items = pd.read_csv(os.path.join(self.data_dir, 'olist_order_items_dataset.csv'))
        self.payments = pd.read_csv(os.path.join(self.data_dir, 'olist_order_payments_dataset.csv'))
        self.products = pd.read_csv(os.path.join(self.data_dir, 'olist_products_dataset.csv'))
        self.customers = pd.read_csv(os.path.join(self.data_dir, 'olist_customers_dataset.csv'))
        self.sellers = pd.read_csv(os.path.join(self.data_dir, 'olist_sellers_dataset.csv'))
        
        try:
            self.category_translation = pd.read_csv(os.path.join(self.data_dir, 'product_category_name_translation.csv'))
            self.products = self.products.merge(self.category_translation, on='product_category_name', how='left')
        except FileNotFoundError:
            self.products['product_category_name_english'] = self.products['product_category_name']
        
    def get_order_context(self, order_id: str) -> Dict[str, Any]:
        order = self.orders[self.orders['order_id'] == order_id]
        if order.empty:
            return {"error": "Order not found"}
        
        order_dict = order.iloc[0].to_dict()
        items = self.order_items[self.order_items['order_id'] == order_id]
        
        items_list = []
        for _, item in items.iterrows():
            product_id = item['product_id']
            seller_id = item['seller_id']
            product = self.products[self.products['product_id'] == product_id]
            
            category = None
            if not product.empty:
                cat_eng = product.iloc[0].get('product_category_name_english')
                if pd.notna(cat_eng):
                    category = str(cat_eng)
            
            items_list.append({
                "order_item_id": int(item['order_item_id']),
                "product_id": str(product_id),
                "seller_id": str(seller_id),
                "price": float(item['price']),
                "freight_value": float(item['freight_value']),
                "category": category,
                "shipping_limit_date": str(item['shipping_limit_date']) if pd.notna(item['shipping_limit_date']) else None
            })
            
        return {
            "order_id": str(order_id),
            "customer_id": str(order_dict.get('customer_id')),
            "order_status": str(order_dict.get('order_status')),
            "order_purchase_timestamp": str(order_dict.get('order_purchase_timestamp')) if pd.notna(order_dict.get('order_purchase_timestamp')) else None,
            "items": items_list
        }
        
    def get_customer_history(self, customer_id: str) -> Dict[str, Any]:
        cust = self.customers[self.customers['customer_id'] == customer_id]
        if cust.empty:
            return {"error": "Customer not found"}
        
        customer_unique_id = cust.iloc[0]['customer_unique_id']
        all_orders = self.customers[self.customers['customer_unique_id'] == customer_unique_id]
        
        merged = all_orders.merge(self.orders, on='customer_id')
        related_order_ids = merged['order_id'].tolist()
        
        return {
            "customer_unique_id": str(customer_unique_id),
            "related_order_ids": [str(x) for x in related_order_ids]
        }
        
    def get_payment_reconciliation(self, order_id: str) -> Dict[str, Any]:
        payments = self.payments[self.payments['order_id'] == order_id]
        items = self.order_items[self.order_items['order_id'] == order_id]
        
        if items.empty and payments.empty:
            return {
                "item_total_brl": None,
                "freight_total_brl": None,
                "expected_total_brl": None,
                "payment_total_brl": None,
                "difference_brl": None,
                "reconciled": None,
                "payments": []
            }
            
        expected_total_brl = items['price'].sum() + items['freight_value'].sum()
        payment_total_brl = payments['payment_value'].sum()
        
        difference_brl = round(float(payment_total_brl) - float(expected_total_brl), 2)
        reconciled = abs(difference_brl) <= 0.10
        
        payment_list = []
        for _, p in payments.iterrows():
            payment_list.append({
                "payment_sequential": int(p['payment_sequential']),
                "payment_type": str(p['payment_type']),
                "payment_value": float(p['payment_value'])
            })
            
        return {
            "item_total_brl": round(float(items['price'].sum()), 2),
            "freight_total_brl": round(float(items['freight_value'].sum()), 2),
            "expected_total_brl": round(float(expected_total_brl), 2),
            "payment_total_brl": round(float(payment_total_brl), 2),
            "difference_brl": difference_brl,
            "reconciled": bool(reconciled),
            "payments": payment_list
        }
        
    def get_delivery_timelines(self, order_id: str) -> Dict[str, Any]:
        order = self.orders[self.orders['order_id'] == order_id]
        if order.empty:
            return {"error": "Order not found"}
        
        order_dict = order.iloc[0].to_dict()
        
        delivered_at_str = order_dict.get('order_delivered_customer_date')
        estimated_at_str = order_dict.get('order_estimated_delivery_date')
        carrier_handoff_at_str = order_dict.get('order_delivered_carrier_date')
        
        delivery_variance_hours = None
        if pd.notna(delivered_at_str) and pd.notna(estimated_at_str):
            try:
                delivered = pd.to_datetime(delivered_at_str)
                estimated = pd.to_datetime(estimated_at_str)
                diff = (delivered - estimated).total_seconds() / 3600.0
                delivery_variance_hours = round(diff, 2)
            except:
                pass
                
        items = self.order_items[self.order_items['order_id'] == order_id]
        seller_analysis = []
        late_handoff_seller_ids = set()
        
        for _, item in items.iterrows():
            shipping_limit = item['shipping_limit_date']
            seller_id = item['seller_id']
            
            handoff_variance = None
            late_handoff = False
            
            if pd.notna(carrier_handoff_at_str) and pd.notna(shipping_limit):
                try:
                    carrier_handoff = pd.to_datetime(carrier_handoff_at_str)
                    limit = pd.to_datetime(shipping_limit)
                    h_diff = (carrier_handoff - limit).total_seconds() / 3600.0
                    handoff_variance = round(h_diff, 2)
                    late_handoff = handoff_variance > 0
                except:
                    pass
            
            if late_handoff:
                late_handoff_seller_ids.add(str(seller_id))
                
            seller_analysis.append({
                "seller_id": str(seller_id),
                "shipping_limit_at": str(shipping_limit) if pd.notna(shipping_limit) else None,
                "handoff_variance_hours": handoff_variance,
                "late_handoff": late_handoff
            })
            
        return {
            "delivered_at": str(delivered_at_str) if pd.notna(delivered_at_str) else None,
            "estimated_delivery_at": str(estimated_at_str) if pd.notna(estimated_at_str) else None,
            "carrier_handoff_at": str(carrier_handoff_at_str) if pd.notna(carrier_handoff_at_str) else None,
            "delivery_variance_hours": delivery_variance_hours,
            "seller_handoff_analysis": seller_analysis,
            "late_handoff_seller_ids": list(late_handoff_seller_ids)
        }

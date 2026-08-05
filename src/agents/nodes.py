import json
import re
from typing import Dict, Any
from .state import GraphState
from .llm_utils import get_llm
from langchain_core.prompts import PromptTemplate

def extract_json(text: Any) -> Dict[str, Any]:
    if hasattr(text, 'content'):
        text = text.content
    if not isinstance(text, str):
        text = str(text)
    # Extract json block from text
    match = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except:
            pass
    try:
        return json.loads(text)
    except:
        # Emergency parse logic
        start = text.find('{')
        end = text.rfind('}')
        if start != -1 and end != -1:
            try:
                return json.loads(text[start:end+1])
            except:
                pass
    return {}

def coordinator_node(state: GraphState, data_loader):
    # This node just loads data based on input IDs and prepares it for agents
    order_id = state['claimed_order_id']
    customer_request = state['customer_request']
    
    order_context = data_loader.get_order_context(order_id)
    state['order_context'] = order_context
    
    if 'customer_id' in order_context and order_context['customer_id']:
        state['customer_history'] = data_loader.get_customer_history(order_context['customer_id'])
    else:
        state['customer_history'] = {}
        
    state['payment_reconciliation'] = data_loader.get_payment_reconciliation(order_id)
    state['delivery_timelines'] = data_loader.get_delivery_timelines(order_id)
    
    return state

def order_agent_node(state: GraphState):
    llm = get_llm()
    prompt = PromptTemplate.from_template(
        "You are the Order Agent. Extract all product_ids and categories from this context and format as JSON with keys 'product_ids' (list) and 'category_names' (list).\nContext: {context}"
    )
    res = llm.invoke(prompt.format(context=json.dumps(state['order_context'])))
    parsed = extract_json(res)
    state['product_context'] = {
        "product_ids": parsed.get('product_ids', []),
        "category_names": parsed.get('category_names', [])
    }
    return state

def customer_agent_node(state: GraphState):
    # The customer agent can just pass through data or use LLM to summarize
    return state

def payment_agent_node(state: GraphState):
    return state

def delivery_agent_node(state: GraphState):
    return state

def policy_agent_node(state: GraphState):
    llm = get_llm()
    # Complex prompt for EC_POLICY_V2
    prompt = PromptTemplate.from_template(
        """You are the Policy Agent. Analyze the facts and apply EC_POLICY_V2 to resolve this ecommerce dispute.
        
Facts:
- Order: {order}
- Payment: {payment}
- Delivery: {delivery}
- Customer History: {customer}

EC_POLICY_V2 Priority:
1. canceled_order_paid: order_status = canceled and total payment > 0. Action: issue_full_refund. Cause: ORDER_CANCELED_AFTER_PAYMENT. Refund: total payment.
2. unavailable_order_paid: order_status = unavailable and total payment > 0. Action: issue_full_refund. Cause: ORDER_UNAVAILABLE_AFTER_PAYMENT. Refund: total payment.
3. late_delivery_seller: delivered after estimate AND carrier received after shipping_limit_date. Action: refund_freight. Cause: SELLER_HANDOFF_AFTER_LIMIT. Refund: total freight.
4. late_delivery_logistics: delivered after estimate AND NO seller handed off late. Action: refund_freight. Cause: CARRIER_DELIVERED_AFTER_ESTIMATE. Refund: total freight.
5. valid_split_payment: >= 2 payments AND difference_brl <= 0.10. Action: explain_valid_split_payment. Cause: MULTIPLE_PAYMENTS_RECONCILED. Refund: 0.
6. unsupported_late_claim: delivered on or before estimate AND payment reconciled. Action: reject_late_refund. Cause: DELIVERY_WITHIN_ESTIMATE. Refund: 0.

Secondary issues (add in order if condition met):
1. multi_item_order: >= 2 item rows
2. multi_seller_order: >= 2 different sellers
3. split_payment: >= 2 payment rows
4. repeat_customer: customer has other orders
5. multiple_categories: >= 2 different categories

Actions rule: add review_seller_handoff or review_carrier_delay, verify_refund_completion, coordinate_multi_seller_case, verify_payment_allocation in order after main action. Don't add verify_payment_allocation if main issue is valid_split_payment.

Output JSON EXACTLY in this schema:
{{
  "primary_issue": "...",
  "secondary_issues": ["..."],
  "case_status": "action_required" or "no_action",
  "confidence": 0.95,
  "ranked_causes": [{{"cause_code": "...", "rank": 1}}],
  "responsible_parties": [{{"party_type": "...", "party_id": "..."}}],
  "recommended_refund_brl": 0.00,
  "resolution_actions": ["..."]
}}

Only output the JSON block. Do not include markdown formatting or explanations.
"""
    )
    
    formatted_prompt = prompt.format(
        order=json.dumps(state['order_context']),
        payment=json.dumps(state['payment_reconciliation']),
        delivery=json.dumps(state['delivery_timelines']),
        customer=json.dumps(state['customer_history'])
    )
    
    res = llm.invoke(formatted_prompt)
    parsed = extract_json(res)
    
    state['case_assessment'] = {
        "primary_issue": parsed.get('primary_issue', 'unsupported_late_claim'),
        "secondary_issues": parsed.get('secondary_issues', []),
        "case_status": parsed.get('case_status', 'no_action'),
        "confidence": parsed.get('confidence', 0.9)
    }
    state['root_cause_analysis'] = {
        "ranked_causes": parsed.get('ranked_causes', []),
        "responsible_parties": parsed.get('responsible_parties', [])
    }
    state['financial_resolution'] = {
        "currency": "BRL",
        "recommended_refund_brl": parsed.get('recommended_refund_brl', 0.0)
    }
    state['resolution_actions'] = parsed.get('resolution_actions', [])
    
    # Generate evidence IDs based on Python logic to ensure strict format correctly
    order_id = state['claimed_order_id']
    evidence_ids = []
    evidence_ids.append(f"order:{order_id}")
    
    for item in state['order_context'].get('items', [])[:5]:
        evidence_ids.append(f"item:{order_id}:{item['order_item_id']}")
    
    for p in state['payment_reconciliation'].get('payments', [])[:5]:
        evidence_ids.append(f"payment:{order_id}:{p['payment_sequential']}")
        
    for p in state['root_cause_analysis'].get('responsible_parties', [])[:3]:
        if p.get('party_type') == 'seller' and p.get('party_id'):
            evidence_ids.append(f"seller:{p['party_id']}")
            
    for rc in state['root_cause_analysis'].get('ranked_causes', [])[:3]:
        if rc.get('cause_code'):
            evidence_ids.append(f"policy:{rc['cause_code']}")
            
    # Deduplicate and limit
    state['evidence_ids'] = list(dict.fromkeys(evidence_ids))[:20]
    
    # Construct affected entities
    seller_ids = list(set([item['seller_id'] for item in state['order_context'].get('items', [])]))
    state['affected_entities'] = {
        "order_ids": [order_id][:5],
        "item_ids": [f"{order_id}:{item['order_item_id']}" for item in state['order_context'].get('items', [])][:5],
        "seller_ids": seller_ids[:3],
        "payment_ids": [f"{order_id}:{p['payment_sequential']}" for p in state['payment_reconciliation'].get('payments', [])][:5]
    }
    
    return state

def verifier_agent_node(state: GraphState):
    # Construct final output
    final_output = {
        "case_id": state['case_id'],
        "case_assessment": state.get('case_assessment', {}),
        "affected_entities": state.get('affected_entities', {}),
        "customer_context": {
            "customer_unique_id": state.get('customer_history', {}).get('customer_unique_id'),
            "related_order_ids": state.get('customer_history', {}).get('related_order_ids', [])[:5]
        },
        "product_context": state.get('product_context', {}),
        "delivery_analysis": state.get('delivery_timelines', {}),
        "payment_reconciliation": state.get('payment_reconciliation', {}),
        "root_cause_analysis": state.get('root_cause_analysis', {}),
        "evidence_ids": state.get('evidence_ids', []),
        "financial_resolution": state.get('financial_resolution', {}),
        "resolution_actions": state.get('resolution_actions', [])[:5]
    }
    
    # Remove 'payments' list from payment_reconciliation as it's not in schema (only expected summary)
    if 'payments' in final_output['payment_reconciliation']:
        del final_output['payment_reconciliation']['payments']
        
    # Remove 'items' from order_context if we were to put it in, but we didn't.
    state['final_output'] = final_output
    state['validation_errors'] = []
    return state

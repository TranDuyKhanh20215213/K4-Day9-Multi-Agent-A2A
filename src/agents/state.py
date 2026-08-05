from typing import Dict, Any, List, TypedDict, Annotated
import operator

class GraphState(TypedDict):
    # Input JSON fields
    case_id: str
    customer_request: Dict[str, Any]
    investigation_scope: Dict[str, Any]
    policy_version: str
    claimed_order_id: str
    
    # Facts from tools
    order_context: Dict[str, Any]
    customer_history: Dict[str, Any]
    payment_reconciliation: Dict[str, Any]
    delivery_timelines: Dict[str, Any]
    
    # Output Schema fields populated by Policy Agent
    case_assessment: Dict[str, Any]
    affected_entities: Dict[str, Any]
    product_context: Dict[str, Any]
    root_cause_analysis: Dict[str, Any]
    evidence_ids: List[str]
    financial_resolution: Dict[str, Any]
    resolution_actions: List[str]
    
    # Internal validation
    validation_errors: List[str]
    final_output: Dict[str, Any]

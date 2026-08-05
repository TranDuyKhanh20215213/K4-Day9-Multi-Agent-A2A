from langgraph.graph import StateGraph, END
from .state import GraphState
from .nodes import coordinator_node, order_agent_node, customer_agent_node, payment_agent_node, delivery_agent_node, policy_agent_node, verifier_agent_node

def build_graph(data_loader):
    # Pass data_loader to coordinator_node using a lambda or wrapper
    def coord_wrapper(state):
        return coordinator_node(state, data_loader)
        
    workflow = StateGraph(GraphState)
    
    workflow.add_node("coordinator", coord_wrapper)
    workflow.add_node("order", order_agent_node)
    workflow.add_node("customer", customer_agent_node)
    workflow.add_node("payment", payment_agent_node)
    workflow.add_node("delivery", delivery_agent_node)
    workflow.add_node("policy", policy_agent_node)
    workflow.add_node("verifier", verifier_agent_node)
    
    workflow.set_entry_point("coordinator")
    workflow.add_edge("coordinator", "order")
    workflow.add_edge("order", "customer")
    workflow.add_edge("customer", "payment")
    workflow.add_edge("payment", "delivery")
    workflow.add_edge("delivery", "policy")
    workflow.add_edge("policy", "verifier")
    workflow.add_edge("verifier", END)
    
    return workflow.compile()

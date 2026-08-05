import os
import sys
import json
from dotenv import load_dotenv
from src.data_loader import OlistDataLoader
from src.agents.graph import build_graph

def run_single(filename_or_id):
    load_dotenv()
    
    # Clean up input string to just get the base name without extension
    if filename_or_id.endswith('.json'):
        base_name = filename_or_id[:-5]
    else:
        base_name = filename_or_id
        
    filename = f"{base_name}.json"
        
    data_dir = os.path.join(os.path.dirname(__file__), 'data')
    input_dir = os.path.join(os.path.dirname(__file__), 'input')
    output_dir = os.path.join(os.path.dirname(__file__), 'output')
    
    file_path = os.path.join(input_dir, filename)
    
    if not os.path.exists(file_path):
        print(f"Error: Could not find input file at {file_path}")
        return
        
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        
    print("Loading data...")
    data_loader = OlistDataLoader(data_dir)
    print("Data loaded. Building graph...")
    
    app = build_graph(data_loader)
    
    print(f"\nProcessing {filename}...")
    
    with open(file_path, 'r', encoding='utf-8') as f:
        input_data = json.load(f)
        
    initial_state = {
        "case_id": input_data.get("case_id"),
        "customer_request": input_data.get("customer_request", {}),
        "investigation_scope": input_data.get("investigation_scope", {}),
        "policy_version": input_data.get("policy_version", "EC_POLICY_V2"),
        "claimed_order_id": input_data.get("customer_request", {}).get("claimed_order_id"),
    }
    
    try:
        result = app.invoke(initial_state)
        final_output = result.get('final_output', {})
        
        # Write final output
        output_path = os.path.join(output_dir, filename)
        with open(output_path, 'w', encoding='utf-8') as out_f:
            json.dump(final_output, out_f, indent=2, ensure_ascii=False)
            
        print(f"\nSUCCESS! Output saved to: {output_path}")
        print("Final Status:", final_output.get("case_assessment", {}).get("case_status"))
        print("Primary Issue:", final_output.get("case_assessment", {}).get("primary_issue"))
        
    except Exception as e:
        print(f"\nERROR processing {filename}: {e}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python run_single.py <ticket_id>")
        print("Example: python run_single.py EC_028")
        sys.exit(1)
        
    run_single(sys.argv[1])

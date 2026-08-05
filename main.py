import os
import glob
import json
from dotenv import load_dotenv
from src.data_loader import OlistDataLoader
from src.agents.graph import build_graph

def main():
    load_dotenv()
    
    data_dir = os.path.join(os.path.dirname(__file__), 'data')
    input_dir = os.path.join(os.path.dirname(__file__), 'input')
    output_dir = os.path.join(os.path.dirname(__file__), 'output')
    
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        
    print("Loading data...")
    data_loader = OlistDataLoader(data_dir)
    print("Data loaded. Building graph...")
    
    app = build_graph(data_loader)
    
    input_files = glob.glob(os.path.join(input_dir, '*.json'))
    
    with open('trace.jsonl', 'w', encoding='utf-8') as trace_file:
        for file_path in sorted(input_files):
            filename = os.path.basename(file_path)
            print(f"Processing {filename}...")
            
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
                    
                # Write trace
                trace_file.write(json.dumps({
                    "case_id": input_data.get("case_id"),
                    "status": "success",
                    "evidence_ids": final_output.get("evidence_ids", [])
                }) + '\n')
            except Exception as e:
                print(f"Error processing {filename}: {e}")
                trace_file.write(json.dumps({
                    "case_id": input_data.get("case_id"),
                    "status": "error",
                    "error": str(e)
                }) + '\n')
                
    print("All done!")

if __name__ == "__main__":
    main()

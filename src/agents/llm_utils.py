import os
from langchain_groq import ChatGroq

def get_llm():
    groq_api_key = os.getenv("GROQ_API_KEY")
    model_id = os.getenv("MODEL_ID", "llama-3.1-8b-instant")
    
    llm = ChatGroq(
        api_key=groq_api_key,
        model_name=model_id,
        temperature=0.1
    )
    
    return llm

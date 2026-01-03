from src.oci_llm import OCILLM

llm = OCILLM()

test_prompt = "Generate a Cypher query to find all nodes: MATCH (n) RETURN n LIMIT 5"

try:
    response = llm.invoke(test_prompt)
    print("✅ Success!")
    print(f"Response: {response}")
except Exception as e:
    print(f"❌ Failed: {e}")

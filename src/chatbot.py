from oci_llm import OCILLM
from neo4j import GraphDatabase
import os
import sys
from dotenv import load_dotenv

# Add src directory to path
sys.path.insert(0, os.path.dirname(__file__))

load_dotenv()

print("🔌 Connecting to Neo4j...")
# Connect to Neo4j
driver = GraphDatabase.driver(
    os.getenv('NEO4J_URI'),
    auth=(os.getenv('NEO4J_USERNAME'), os.getenv('NEO4J_PASSWORD'))
)

print("🤖 Initializing OCI LLM...\n")
# Initialize OCI services
llm = OCILLM()

# Get graph schema with actual examples
print("\n📊 Loading graph schema and examples...")
with driver.session() as session:
    # Get node types
    node_types = session.run("CALL db.labels()").data()
    # Get relationship types
    rel_types = session.run("CALL db.relationshipTypes()").data()

    # Get sample data to show the LLM
    sample_nodes = session.run("""
        MATCH (n:BizzObject) 
        RETURN n.name as name, n.type as type 
        LIMIT 10
    """).data()

    sample_rels = session.run("""
        MATCH (from:BizzObject)-[r]->(to:BizzObject)
        RETURN from.name as from_name, type(r) as rel_type, to.name as to_name
        LIMIT 5
    """).data()

    # Build comprehensive schema
    schema = f"""
DATABASE SCHEMA:
===============
Node Labels: {', '.join([r['label'] for r in node_types])}
Relationship Types: {', '.join([r['relationshipType'] for r in rel_types])}

NODE PROPERTIES:
- id: unique identifier
- type: object type (e.g., "BPMN:BPMN_Task", "ArchiMate:BusinessActor")
- name: object name (may be in Arabic or English)

SAMPLE NODES IN DATABASE:
{chr(10).join([f"- {n['name']} (type: {n['type']})" for n in sample_nodes[:5]])}

SAMPLE RELATIONSHIPS:
{chr(10).join([f"- {r['from_name']} --[{r['rel_type']}]--> {r['to_name']}" for r in sample_rels])}
"""

print("\n" + "="*80)
print("GRAPH SCHEMA")
print("="*80)
print(schema)
print("="*80 + "\n")

CYPHER_TEMPLATE = """You are a Neo4j Cypher query expert. Generate ONLY a valid Cypher query based on the user's question.

{schema}

IMPORTANT RULES:
1. Return ONLY the Cypher query - no explanations, no markdown, no code blocks
2. All nodes have label :BizzObject
3. Use actual node names from the schema above
4. For "all tasks", use: MATCH (n:BizzObject) WHERE n.type CONTAINS 'Task' RETURN n
5. For "count", use: MATCH ... RETURN count(*) as count
6. For "what comes after", use: MATCH (from:BizzObject)-[r]->(to:BizzObject) WHERE from.name = 'name' RETURN to
7. Always include LIMIT 25 unless counting

EXAMPLES:
Q: "Show all tasks"
A: MATCH (n:BizzObject) WHERE n.type CONTAINS 'Task' RETURN n.name, n.type LIMIT 25

Q: "What comes after Start event"
A: MATCH (from:BizzObject)-[r]->(to:BizzObject) WHERE from.type CONTAINS 'StartEvent' RETURN to.name, to.type, type(r) LIMIT 25

Q: "Count all nodes"
A: MATCH (n:BizzObject) RETURN count(n) as total

Q: "List data inputs"
A: MATCH (n:BizzObject) WHERE n.type CONTAINS 'DataInput' RETURN n.name, n.type LIMIT 25

USER QUESTION: {question}

Generate the Cypher query now:"""

print("🤖 BiZZdesign Chatbot Ready!")
print("   Powered by OCI Generative AI")
print("\nAsk questions about your BPMN processes and architecture.")
print("Type 'quit' to exit.\n")

# Example questions
examples = [
    "Show me all BPMN tasks",
    "What comes after the Start event?",
    "Count all nodes in the system",
    "List all data inputs",
    "Show all sequence flows",
    "What is connected to 'الخطوة الأولى'?",
]

print("💡 Example questions:")
for i, ex in enumerate(examples, 1):
    print(f"   {i}. {ex}")
print("\n" + "="*80 + "\n")

while True:
    question = input("❓ Your question: ").strip()

    if question.lower() in ['quit', 'exit', 'q']:
        print("\n👋 Goodbye!")
        break

    if not question:
        continue

    # Handle numbered shortcuts
    if question.isdigit():
        q_num = int(question)
        if 1 <= q_num <= len(examples):
            question = examples[q_num - 1]
            print(f"   → {question}")
        else:
            print("   Invalid number. Try again.\n")
            continue

    try:
        print("\n⏳ Generating Cypher query...")

        # Generate Cypher query using OCI LLM
        prompt = CYPHER_TEMPLATE.format(schema=schema, question=question)
        cypher_query = llm.invoke(prompt, temperature=0.1)

        # Clean up the query
        cypher_query = cypher_query.strip()
        # Remove markdown code blocks
        if '```' in cypher_query:
            lines = cypher_query.split('\n')
            cypher_query = '\n'.join(
                [l for l in lines if not l.strip().startswith('```')])
        cypher_query = cypher_query.strip()

        print(f"\n🔍 Generated Cypher:")
        print("─" * 80)
        print(cypher_query)
        print("─" * 80)

        # Execute query
        print("\n⏳ Executing query...")
        with driver.session() as session:
            result = session.run(cypher_query)
            records = list(result)

            if not records:
                print("\n📭 No results found.")
                print("💡 Tip: Try rephrasing or check if the data exists in Neo4j")
            else:
                print(f"\n📊 Found {len(records)} result(s):\n")

                # Display results
                for i, record in enumerate(records[:25], 1):
                    record_dict = dict(record)
                    print(f"{i}. ", end="")

                    # Format output nicely
                    items = []
                    for key, value in record_dict.items():
                        if value is not None:
                            # Handle node objects
                            if hasattr(value, 'get'):
                                name = value.get('name', 'N/A')
                                type_val = value.get('type', 'N/A')
                                items.append(f"{key}: {name} ({type_val})")
                            else:
                                items.append(f"{key}: {value}")

                    print(" | ".join(items))

                if len(records) > 25:
                    print(
                        f"\n... and {len(records) - 25} more results (showing first 25)")

        print("\n" + "="*80 + "\n")

    except Exception as e:
        print(f"\n❌ Error: {e}")
        print("\n💡 Tip: Try a simpler question or rephrase.\n")
        print("="*80 + "\n")

driver.close()
print("\n✅ Connection closed.")

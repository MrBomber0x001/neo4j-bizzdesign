from oci_llm import OCILLM
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from neo4j import GraphDatabase
import os
import sys
from dotenv import load_dotenv
import json
from pathlib import Path

# Add src directory to path
sys.path.insert(0, os.path.dirname(__file__))

load_dotenv()

app = FastAPI(title="BiZZdesign Neo4j Chatbot")

# Setup templates
BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# Initialize Neo4j connection
driver = GraphDatabase.driver(
    os.getenv('NEO4J_URI'),
    auth=(os.getenv('NEO4J_USERNAME'), os.getenv('NEO4J_PASSWORD'))
)

# Initialize OCI LLM
llm = OCILLM()

# Get schema


def get_schema():
    with driver.session() as session:
        node_types = session.run("CALL db.labels()").data()
        rel_types = session.run("CALL db.relationshipTypes()").data()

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

        schema = f"""
DATABASE SCHEMA:
Node Labels: {', '.join([r['label'] for r in node_types])}
Relationship Types: {', '.join([r['relationshipType'] for r in rel_types])}

SAMPLE NODES:
{chr(10).join([f"- {n['name']} (type: {n['type']})" for n in sample_nodes[:5]])}

SAMPLE RELATIONSHIPS:
{chr(10).join([f"- {r['from_name']} --[{r['rel_type']}]--> {r['to_name']}" for r in sample_rels])}
"""
        return schema


schema = get_schema()

CYPHER_TEMPLATE = """You are a Neo4j Cypher query expert. Generate ONLY a valid Cypher query.

{schema}

RULES:
1. Return ONLY the Cypher query
2. All nodes have label :BizzObject
3. Use actual node names from schema
4. Always include LIMIT 25 unless counting

EXAMPLES:
Q: "Show all tasks"
A: MATCH (n:BizzObject) WHERE n.type CONTAINS 'Task' RETURN n.name, n.type LIMIT 25

Q: "What comes after Start event"
A: MATCH (from:BizzObject)-[r]->(to:BizzObject) WHERE from.type CONTAINS 'StartEvent' RETURN to.name, to.type, type(r) LIMIT 25

USER QUESTION: {question}

Cypher query:"""


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/api/query")
async def query(request: Request):
    data = await request.json()
    question = data.get("question", "")

    try:
        # Generate Cypher
        prompt = CYPHER_TEMPLATE.format(schema=schema, question=question)
        cypher_query = llm.invoke(prompt, temperature=0.1)

        # Clean query
        cypher_query = cypher_query.strip()
        if '```' in cypher_query:
            lines = cypher_query.split('\n')
            cypher_query = '\n'.join(
                [l for l in lines if not l.strip().startswith('```')])
        cypher_query = cypher_query.strip()

        # Execute query
        with driver.session() as session:
            result = session.run(cypher_query)
            records = []
            for record in result:
                record_dict = {}
                for key, value in record.items():
                    if hasattr(value, '__dict__'):
                        # Node object
                        record_dict[key] = dict(value)
                    else:
                        record_dict[key] = value
                records.append(record_dict)

        return {
            "success": True,
            "cypher": cypher_query,
            "results": records[:25],
            "count": len(records)
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "cypher": cypher_query if 'cypher_query' in locals() else ""
        }


@app.get("/api/stats")
async def stats():
    try:
        with driver.session() as session:
            node_count = session.run(
                "MATCH (n:BizzObject) RETURN count(n) as count").single()["count"]
            rel_count = session.run(
                "MATCH ()-[r]->() RETURN count(r) as count").single()["count"]

            task_count = session.run(
                "MATCH (n:BizzObject) WHERE n.type CONTAINS 'Task' RETURN count(n) as count").single()["count"]

        return {
            "nodes": node_count,
            "relationships": rel_count,
            "tasks": task_count
        }
    except Exception as e:
        return {"error": str(e)}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)

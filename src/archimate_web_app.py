from archimate_function_handler import ArchimateFunctionHandler
from oci_llm import OCILLM
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import os
import sys
from dotenv import load_dotenv
import json
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))

load_dotenv()

app = FastAPI(title="ArchiMate Impact Analysis")

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

print("🤖 Initializing services...")
llm = OCILLM()
function_handler = ArchimateFunctionHandler()

FUNCTION_CALLING_TEMPLATE = """You are an enterprise architecture assistant. Analyze the question and respond ONLY with valid JSON.

Available functions:
{functions}

Sample elements:
- AppServer-01, AppServer-02, DBServer-01 (servers)
- Loan Management System, Credit Scoring System (applications)
- Loan Application Processing (business process)
- Loan Officer (user role)

User Question: {question}

Respond with ONLY ONE of these JSON formats (no extra text):

For impact analysis:
{{"function": "function_name", "arguments": {{"node_name": "exact name"}}}}

For general questions:
{{"answer": "your response"}}

JSON Response:"""


def extract_json(text: str) -> dict:
    """Extract JSON from LLM response"""
    import re
    text = re.sub(r'```json\s*', '', text)
    text = re.sub(r'```\s*', '', text)

    json_match = re.search(r'\{.*\}', text, re.DOTALL)
    if json_match:
        try:
            return json.loads(json_match.group())
        except json.JSONDecodeError:
            pass

    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        return {"error": "Could not parse response", "raw": text}


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse("archimate_index.html", {"request": request})


@app.post("/api/analyze")
async def analyze(request: Request):
    """Analyze impact using function calling"""
    data = await request.json()
    question = data.get("question", "")

    try:
        # Get LLM to decide function
        prompt = FUNCTION_CALLING_TEMPLATE.format(
            functions=function_handler.get_functions_description(),
            question=question
        )

        response = llm.invoke(prompt, temperature=0.1)
        parsed = extract_json(response)

        if "function" in parsed:
            func_name = parsed["function"]
            arguments = parsed["arguments"]

            result = function_handler.execute_function(func_name, arguments)

            return {
                "success": True,
                "function_called": func_name,
                "arguments": arguments,
                "result": result
            }

        elif "answer" in parsed:
            return {
                "success": True,
                "answer": parsed["answer"]
            }

        else:
            return {
                "success": False,
                "error": parsed.get("error", "Unknown error"),
                "raw": parsed.get("raw", response)
            }

    except Exception as e:
        return {
            "success": False,
            "error": str(e)
        }


@app.get("/api/systems")
async def get_systems():
    """Get list of all systems"""
    try:
        analyzer = function_handler.analyzer
        with analyzer.driver.session() as session:
            systems = session.run("""
                MATCH (s:System)
                RETURN s.id as id, s.name as name
                ORDER BY s.name
            """).data()

            return {"systems": systems}
    except Exception as e:
        return {"error": str(e), "systems": []}


@app.get("/api/stats")
async def stats(system_id: str = None):
    """Get architecture statistics for a specific system"""
    try:
        analyzer = function_handler.analyzer
        with analyzer.driver.session() as session:

            where_clause = "WHERE n.system_id = $system_id" if system_id else ""
            params = {"system_id": system_id} if system_id else {}

            stats = session.run(f"""
                MATCH (n:ArchimateElement)
                {where_clause}
                RETURN n.layer as layer, count(n) as count
                ORDER BY layer
            """, **params).data()

            total = session.run(f"""
                MATCH (n:ArchimateElement)
                {where_clause}
                RETURN count(n) as count
            """, **params).single()["count"]

            rel_count = session.run(f"""
                MATCH (n:ArchimateElement)-[r]->(m:ArchimateElement)
                {where_clause.replace('n.', 'n.').replace('WHERE', 'WHERE')}
                RETURN count(r) as count
            """, **params).single()["count"]

            return {
                "by_layer": stats,
                "total_nodes": total,
                "total_relationships": rel_count
            }
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/graph")
async def get_graph(system_id: str = None):
    """Get graph data for visualization (filtered by system)"""
    try:
        analyzer = function_handler.analyzer
        with analyzer.driver.session() as session:

            where_clause = "WHERE n.system_id = $system_id" if system_id else ""
            params = {"system_id": system_id} if system_id else {}

            # Get nodes
            nodes_result = session.run(f"""
                MATCH (n:ArchimateElement)
                {where_clause}
                RETURN n.id as id, n.name as name, n.type as type, 
                       n.layer as layer, n.category as category, n.system_id as system_id
            """, **params)

            nodes = []
            for record in nodes_result:
                nodes.append({
                    "id": record["id"],
                    "name": record["name"],
                    "type": record["type"],
                    "layer": record["layer"],
                    "category": record.get("category", ""),
                    "system_id": record.get("system_id", "")
                })

            print(
                f"✅ Loaded {len(nodes)} nodes for system: {system_id or 'all'}")

            # Get relationships
            links_result = session.run(f"""
                MATCH (source:ArchimateElement)-[r]->(target:ArchimateElement)
                {where_clause.replace('n.', 'source.')}
                RETURN source.id as source, target.id as target, type(r) as type
            """, **params)

            links = []
            for record in links_result:
                links.append({
                    "source": record["source"],
                    "target": record["target"],
                    "type": record["type"]
                })

            print(f"✅ Loaded {len(links)} links")

            return {
                "nodes": nodes,
                "links": links
            }
    except Exception as e:
        print(f"❌ Graph error: {e}")
        import traceback
        traceback.print_exc()
        return {"error": str(e), "nodes": [], "links": []}

if __name__ == "__main__":
    import uvicorn
    print("\n🚀 Starting ArchiMate Web Interface...")
    print("   Open: http://127.0.0.1:8080\n")
    uvicorn.run(app, host="127.0.0.1", port=8080)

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
        db = function_handler.analyzer.db
        systems = list(db.systems.find({}, {"_id": 1, "name": 1}).sort("name", 1))
        return {"systems": [{"id": s["_id"], "name": s["name"]} for s in systems]}
    except Exception as e:
        return {"error": str(e), "systems": []}


@app.get("/api/stats")
async def stats(system_id: str = None):
    """Get architecture statistics for a specific system"""
    try:
        db = function_handler.analyzer.db
        match_filter = {"system_id": system_id} if system_id else {}

        # Count by layer
        pipeline = [
            {"$match": match_filter} if match_filter else {"$match": {}},
            {"$group": {"_id": "$layer", "count": {"$sum": 1}}},
            {"$sort": {"_id": 1}}
        ]
        layer_stats = list(db.elements.aggregate(pipeline))
        by_layer = [{"layer": s["_id"], "count": s["count"]} for s in layer_stats]

        total = db.elements.count_documents(match_filter)

        rel_filter = {"system_id": system_id} if system_id else {}
        rel_count = db.relationships.count_documents(rel_filter)

        return {
            "by_layer": by_layer,
            "total_nodes": total,
            "total_relationships": rel_count
        }
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/graph")
async def get_graph(system_id: str = None):
    """Get graph data for visualization (filtered by system)"""
    try:
        db = function_handler.analyzer.db
        match_filter = {"system_id": system_id} if system_id else {}

        # Get nodes
        elements = list(db.elements.find(match_filter))
        nodes = [{
            "id": e["_id"],
            "name": e["name"],
            "type": e["type"],
            "layer": e["layer"],
            "category": e.get("category", ""),
            "system_id": e.get("system_id", "")
        } for e in elements]

        print(f"✅ Loaded {len(nodes)} nodes for system: {system_id or 'all'}")

        # Get relationships
        rel_filter = {"system_id": system_id} if system_id else {}
        rels = list(db.relationships.find(rel_filter))
        links = [{
            "source": r["source"],
            "target": r["target"],
            "type": r["type"]
        } for r in rels]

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

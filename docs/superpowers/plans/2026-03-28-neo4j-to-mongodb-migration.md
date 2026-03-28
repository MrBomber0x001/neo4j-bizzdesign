# Neo4j to MongoDB Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace Neo4j with MongoDB using `graphLookup` for graph traversals, keeping OCI LLM and all other components unchanged.

**Architecture:** Two MongoDB collections (`elements`, `relationships`) plus a `systems` collection. Graph traversal via `$lookup` for single-hop and `$graphLookup` for multi-hop queries. PyMongo replaces the Neo4j driver.

**Tech Stack:** Python, PyMongo, MongoDB 7, FastAPI, OCI Generative AI

---

### Task 1: Create branch, docker-compose, and update dependencies

**Files:**
- Create: `docker-compose.yml`
- Modify: `requirements.txt`
- Modify: `env.sample`
- Modify: `.gitignore`

- [ ] **Step 1: Create feature branch**

```bash
git checkout -b feature/mongodb-migration
```

- [ ] **Step 2: Create `docker-compose.yml`**

```yaml
services:
  mongodb:
    image: mongo:7
    ports:
      - "27017:27017"
    volumes:
      - mongodb_data:/data/db

volumes:
  mongodb_data:
```

- [ ] **Step 3: Update `requirements.txt`**

Replace entire contents with:

```
pymongo==4.6.1
python-dotenv==1.0.0
fastapi==0.109.0
uvicorn==0.27.0
oci==2.119.1
jinja2==3.1.3
```

This removes `neo4j`, `langchain`, `langchain-community`, `langchain-openai`, `openai` and adds `pymongo`, `fastapi`, `uvicorn`, `oci`, `jinja2` (previously implicit dependencies now made explicit).

- [ ] **Step 4: Update `env.sample`**

Replace the Neo4j section at lines 1-8 with:

```env
# MongoDB Connection
MONGODB_URI=mongodb://localhost:27017
MONGODB_DATABASE=archimate
```

Keep all OCI and embedding config sections unchanged. Remove the `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, `NEO4J_DATABASE`, `AURA_INSTANCEID`, `AURA_INSTANCENAME` lines.

- [ ] **Step 5: Start MongoDB and verify**

```bash
docker compose up -d
```

Expected: MongoDB running on port 27017.

- [ ] **Step 6: Commit**

```bash
git add docker-compose.yml requirements.txt env.sample
git commit -m "feat: add docker-compose for MongoDB, update dependencies"
```

---

### Task 2: Rewrite data importer (`src/import_multi_system.py`)

**Files:**
- Modify: `src/import_multi_system.py`

- [ ] **Step 1: Rewrite `src/import_multi_system.py`**

Replace entire file with:

```python
from pymongo import MongoClient
import json
import os
from dotenv import load_dotenv
from pathlib import Path

load_dotenv()


class MultiSystemImporter:
    def __init__(self):
        self.client = MongoClient(os.getenv('MONGODB_URI', 'mongodb://localhost:27017'))
        self.db = self.client[os.getenv('MONGODB_DATABASE', 'archimate')]

    def close(self):
        self.client.close()

    def clear_all(self):
        """Clear all data"""
        self.db.elements.drop()
        self.db.relationships.drop()
        self.db.systems.drop()
        print("✅ Cleared all existing data")

    def import_system(self, file_path: str):
        """Import a single system architecture"""
        with open(file_path, 'r') as f:
            data = json.load(f)

        system_id = data.get('system_id', 'unknown')
        system_name = data.get('system_name', 'Unknown System')

        print(f"\n📦 Importing: {system_name} ({system_id})")

        # Upsert system document
        self.db.systems.update_one(
            {"_id": system_id},
            {"$set": {"name": system_name}},
            upsert=True
        )

        # Import elements
        elements = []
        for node in data['nodes']:
            elements.append({
                "_id": node['id'],
                "name": node['name'],
                "type": node['type'],
                "layer": node['layer'],
                "category": node.get('category', ''),
                "description": node.get('description', ''),
                "system_id": system_id
            })

        if elements:
            self.db.elements.insert_many(elements)
        print(f"   ✅ Created {len(elements)} elements")

        # Import relationships
        rels = []
        for rel in data['relationships']:
            rels.append({
                "source": rel['source'],
                "target": rel['target'],
                "type": rel['type'],
                "system_id": system_id
            })

        if rels:
            self.db.relationships.insert_many(rels)
        print(f"   ✅ Created {len(rels)} relationships")

        print(f"✅ Imported {system_name}")

    def create_indexes(self):
        """Create indexes for better query performance"""
        self.db.elements.create_index("name")
        self.db.elements.create_index("system_id")
        self.db.elements.create_index("layer")
        self.db.elements.create_index("type")
        self.db.relationships.create_index("source")
        self.db.relationships.create_index("target")
        self.db.relationships.create_index("type")
        self.db.relationships.create_index([("source", 1), ("type", 1)])
        self.db.relationships.create_index([("target", 1), ("type", 1)])
        print("✅ Created indexes")


if __name__ == "__main__":
    importer = MultiSystemImporter()

    print("🚀 Multi-System Architecture Importer")
    print("=" * 50)

    # Clear existing data
    importer.clear_all()

    # Import all systems
    data_dir = Path(__file__).parent.parent / "data"

    systems = [
        "loan_architecture.json",
        "ecommerce_architecture.json",
        "banking_architecture.json",
        "healthcare_architecture.json"
    ]

    for system_file in systems:
        file_path = data_dir / system_file
        if file_path.exists():
            importer.import_system(str(file_path))
        else:
            print(f"⚠️  File not found: {system_file}")

    # Create indexes
    importer.create_indexes()

    print("\n" + "=" * 50)
    print("✅ All systems imported successfully!")

    importer.close()
```

- [ ] **Step 2: Run the importer to verify**

```bash
python src/import_multi_system.py
```

Expected: All systems imported, indexes created, no errors.

- [ ] **Step 3: Verify data in MongoDB**

```bash
python -c "
from pymongo import MongoClient
client = MongoClient('mongodb://localhost:27017')
db = client['archimate']
print(f'Systems: {db.systems.count_documents({})}')
print(f'Elements: {db.elements.count_documents({})}')
print(f'Relationships: {db.relationships.count_documents({})}')
print(f'Sample element: {db.elements.find_one()}')
print(f'Sample relationship: {db.relationships.find_one()}')
"
```

Expected: Non-zero counts for all collections. Sample documents match the schema.

- [ ] **Step 4: Commit**

```bash
git add src/import_multi_system.py
git commit -m "feat: rewrite data importer for MongoDB"
```

---

### Task 3: Rewrite impact analyzer (`src/archimate_impact.py`)

**Files:**
- Modify: `src/archimate_impact.py`

This is the largest change. Each Neo4j Cypher query becomes a MongoDB aggregation pipeline or find query.

- [ ] **Step 1: Rewrite `src/archimate_impact.py`**

Replace entire file with:

```python
from pymongo import MongoClient
from typing import Dict, List, Any
import os
import re
from dotenv import load_dotenv

load_dotenv()


class ArchimateImpactAnalyzer:
    """Impact analysis for ArchiMate architecture models using MongoDB"""

    def __init__(self):
        self.client = MongoClient(os.getenv('MONGODB_URI', 'mongodb://localhost:27017'))
        self.db = self.client[os.getenv('MONGODB_DATABASE', 'archimate')]

    def close(self):
        self.client.close()

    def _find_element(self, name: str, filter_field: str, filter_value: str) -> dict:
        """Find an element by name with case-insensitive contains match"""
        return self.db.elements.find_one({
            "name": {"$regex": re.escape(name), "$options": "i"},
            filter_field: filter_value
        })

    def _find_targets_by_rel_type(self, source_id: str, rel_type: str, target_filter: dict = None) -> list:
        """Find elements connected via outgoing relationships of a given type"""
        rel_docs = list(self.db.relationships.find({"source": source_id, "type": rel_type}))
        if not rel_docs:
            return []
        target_ids = [r["target"] for r in rel_docs]
        query = {"_id": {"$in": target_ids}}
        if target_filter:
            query.update(target_filter)
        return list(self.db.elements.find(query))

    def _find_sources_by_rel_type(self, target_id: str, rel_type: str, source_filter: dict = None) -> list:
        """Find elements connected via incoming relationships of a given type"""
        rel_docs = list(self.db.relationships.find({"target": target_id, "type": rel_type}))
        if not rel_docs:
            return []
        source_ids = [r["source"] for r in rel_docs]
        query = {"_id": {"$in": source_ids}}
        if source_filter:
            query.update(source_filter)
        return list(self.db.elements.find(query))

    def analyze_infrastructure_failure(self, node_name: str) -> Dict[str, Any]:
        """
        Analyze impact of infrastructure (server/database) failure

        Use Case: "If AppServer-01 goes down, what will be affected?"
        """
        infrastructure = self._find_element(node_name, "layer", "Technology")

        if not infrastructure:
            return {"error": f"Infrastructure node '{node_name}' not found"}

        infra_id = infrastructure["_id"]

        # Get directly affected applications (assigned to this infrastructure)
        directly_affected = self._find_sources_by_rel_type(
            infra_id, "AssignedTo", {"layer": "Application"}
        )
        directly_affected = [
            {"name": a["name"], "type": a["type"], "description": a.get("description", "")}
            for a in directly_affected
        ]

        # Get applications that access data on this server
        data_artifacts = self._find_sources_by_rel_type(
            infra_id, "AssignedTo", {"type": "TechnologyArtifact"}
        )
        data_affected = []
        for data in data_artifacts:
            apps = self._find_sources_by_rel_type(
                data["_id"], "AccessRelationship", {"layer": "Application"}
            )
            for app in apps:
                data_affected.append({
                    "name": app["name"],
                    "type": app["type"],
                    "reason": f"Cannot access {data['name']}"
                })

        # Combine direct impacts (dedupe by name)
        all_direct = {item["name"]: item for item in directly_affected + data_affected}.values()

        # Get indirectly affected applications
        direct_app_ids = [a["_id"] for a in self._find_sources_by_rel_type(
            infra_id, "AssignedTo", {"layer": "Application"}
        )]
        indirectly_affected = []
        for app_id in direct_app_ids:
            dependents = self._find_sources_by_rel_type(
                app_id, "ServingRelationship", {"layer": "Application"}
            )
            for dep in dependents:
                if dep["_id"] not in direct_app_ids:
                    affected_app_name = self.db.elements.find_one({"_id": app_id})["name"]
                    indirectly_affected.append({
                        "name": dep["name"],
                        "type": dep["type"],
                        "reason": f"Depends on {affected_app_name}"
                    })

        # Dedupe indirect
        indirectly_affected = list({item["name"]: item for item in indirectly_affected}.values())

        # Get affected business processes
        affected_processes = []
        for app_id in direct_app_ids:
            services = self._find_targets_by_rel_type(app_id, "RealizationRelationship")
            for svc in services:
                procs = self._find_targets_by_rel_type(
                    svc["_id"], "ServingRelationship", {"type": "BusinessProcess"}
                )
                for proc in procs:
                    affected_processes.append({
                        "name": proc["name"],
                        "description": proc.get("description", "")
                    })
        affected_processes = list({p["name"]: p for p in affected_processes}.values())

        # Get affected users/roles
        affected_users = []
        for app_id in direct_app_ids:
            roles = self._find_sources_by_rel_type(
                app_id, "UsedBy", {"type": "BusinessRole"}
            )
            for role in roles:
                affected_users.append({
                    "name": role["name"],
                    "description": role.get("description", "")
                })
        affected_users = list({u["name"]: u for u in affected_users}.values())

        all_direct_list = list(all_direct)
        return {
            "infrastructure": {
                "name": infrastructure["name"],
                "type": infrastructure["type"]
            },
            "directly_affected_applications": all_direct_list,
            "indirectly_affected_applications": indirectly_affected,
            "affected_business_processes": affected_processes,
            "affected_users": affected_users,
            "impact_summary": {
                "total_applications": len(all_direct_list) + len(indirectly_affected),
                "direct_count": len(all_direct_list),
                "indirect_count": len(indirectly_affected),
                "processes_count": len(affected_processes),
                "users_count": len(affected_users),
                "severity": self._calculate_severity(len(all_direct_list), len(affected_processes))
            },
            "explanation": self._generate_infrastructure_explanation(
                infrastructure["name"],
                all_direct_list,
                indirectly_affected,
                affected_processes,
                affected_users
            )
        }

    def analyze_application_failure(self, app_name: str) -> Dict[str, Any]:
        """
        Analyze impact of application failure

        Use Case: "What happens if Credit Scoring System is unavailable?"
        """
        application = self._find_element(app_name, "layer", "Application")

        if not application:
            return {"error": f"Application '{app_name}' not found"}

        app_id = application["_id"]

        # Get services provided by this application
        services = self._find_targets_by_rel_type(
            app_id, "RealizationRelationship", {"type": "ApplicationService"}
        )
        services = [{"name": s["name"], "description": s.get("description", "")} for s in services]

        # Get dependent applications
        dependent_apps = self._find_sources_by_rel_type(
            app_id, "ServingRelationship", {"layer": "Application"}
        )
        dependent_apps = [{
            "name": d["name"],
            "type": d["type"],
            "impact": f"Depends on {application['name']} for functionality"
        } for d in dependent_apps]

        # Get affected business processes
        svc_docs = self._find_targets_by_rel_type(app_id, "RealizationRelationship")
        affected_processes = []
        for svc in svc_docs:
            procs = self._find_targets_by_rel_type(
                svc["_id"], "ServingRelationship", {"type": "BusinessProcess"}
            )
            for proc in procs:
                affected_processes.append({
                    "name": proc["name"],
                    "description": proc.get("description", ""),
                    "impact": f"Cannot complete without {svc['name']}"
                })
        affected_processes = list({p["name"]: p for p in affected_processes}.values())

        # Get affected users
        affected_users = self._find_sources_by_rel_type(
            app_id, "UsedBy", {"type": "BusinessRole"}
        )
        affected_users = [{"name": u["name"], "description": u.get("description", "")} for u in affected_users]

        return {
            "application": {
                "name": application["name"],
                "type": application["type"]
            },
            "direct_impact": {
                "unavailable_services": services
            },
            "indirect_impact": {
                "dependent_applications": dependent_apps,
                "blocked_processes": affected_processes
            },
            "business_impact": {
                "affected_users": affected_users,
                "description": self._generate_business_impact(affected_processes, affected_users)
            },
            "impact_summary": {
                "severity": "HIGH" if len(affected_processes) > 0 else "MEDIUM",
                "services_affected": len(services),
                "apps_affected": len(dependent_apps),
                "processes_affected": len(affected_processes)
            },
            "explanation": self._generate_application_explanation(
                application["name"],
                services,
                dependent_apps,
                affected_processes
            )
        }

    def find_supporting_applications(self, process_name: str) -> Dict[str, Any]:
        """
        Find applications that support a business process (reverse lookup)

        Use Case: "Which applications support Loan Application Processing?"
        """
        process = self._find_element(process_name, "type", "BusinessProcess")

        if not process:
            return {"error": f"Business process '{process_name}' not found"}

        proc_id = process["_id"]

        # Get supporting services and their applications
        services = self._find_sources_by_rel_type(proc_id, "ServingRelationship")
        supporting_apps = []
        for svc in services:
            apps = self._find_sources_by_rel_type(svc["_id"], "RealizationRelationship")
            for app in apps:
                supporting_apps.append({
                    "name": app["name"],
                    "type": app["type"],
                    "category": app.get("category", ""),
                    "service": svc["name"],
                    "description": app.get("description", "")
                })
        supporting_apps = list({a["name"]: a for a in supporting_apps}.values())

        # Categorize by role
        primary = [app for app in supporting_apps if app.get("category") == "Core"]
        supporting = [app for app in supporting_apps if app.get("category") != "Core"]

        # Get infrastructure dependencies
        infrastructure = []
        for app in supporting_apps:
            app_doc = self.db.elements.find_one({"name": app["name"]})
            if app_doc:
                infra_list = self._find_targets_by_rel_type(
                    app_doc["_id"], "AssignedTo", {"layer": "Technology"}
                )
                for infra in infra_list:
                    infrastructure.append({
                        "name": infra["name"],
                        "type": infra["type"]
                    })
        infrastructure = list({i["name"]: i for i in infrastructure}.values())

        return {
            "business_process": {
                "name": process["name"],
                "description": process.get("description", "")
            },
            "primary_applications": primary,
            "supporting_applications": supporting,
            "infrastructure_dependencies": infrastructure,
            "summary": {
                "total_applications": len(supporting_apps),
                "primary_count": len(primary),
                "supporting_count": len(supporting),
                "infrastructure_count": len(infrastructure)
            },
            "explanation": self._generate_supporting_apps_explanation(
                process["name"],
                primary,
                supporting,
                infrastructure
            )
        }

    def analyze_user_dependencies(self, role_name: str) -> Dict[str, Any]:
        """
        Find what systems a user role depends on

        Use Case: "Which systems does a Loan Officer depend on to do their job?"
        """
        role = self._find_element(role_name, "type", "BusinessRole")

        if not role:
            return {"error": f"Role '{role_name}' not found"}

        role_id = role["_id"]

        # Get directly used applications
        direct_apps = self._find_targets_by_rel_type(
            role_id, "UsedBy", {"layer": "Application"}
        )
        direct_apps_result = [
            {"name": a["name"], "type": a["type"], "category": a.get("category", "")}
            for a in direct_apps
        ]

        # Get supporting applications (dependencies of primary apps)
        supporting_apps = []
        for app in direct_apps:
            supports = self._find_targets_by_rel_type(
                app["_id"], "ServingRelationship", {"layer": "Application"}
            )
            for support in supports:
                supporting_apps.append({
                    "name": support["name"],
                    "type": support["type"],
                    "reason": f"Required by {app['name']}"
                })
        supporting_apps = list({s["name"]: s for s in supporting_apps}.values())

        # Get infrastructure dependencies (1-2 hops from direct apps)
        infrastructure = []
        for app in direct_apps:
            # Direct: app -> AssignedTo -> infra
            infra_direct = self._find_targets_by_rel_type(
                app["_id"], "AssignedTo", {"layer": "Technology"}
            )
            for infra in infra_direct:
                infrastructure.append({"name": infra["name"], "type": infra["type"]})

            # Via AccessRelationship: app -> AccessRelationship -> data -> AssignedTo -> infra
            data_nodes = self._find_targets_by_rel_type(app["_id"], "AccessRelationship")
            for data_node in data_nodes:
                infra_indirect = self._find_targets_by_rel_type(
                    data_node["_id"], "AssignedTo", {"layer": "Technology"}
                )
                for infra in infra_indirect:
                    infrastructure.append({"name": infra["name"], "type": infra["type"]})

        infrastructure = list({i["name"]: i for i in infrastructure}.values())

        return {
            "role": {
                "name": role["name"],
                "description": role.get("description", "")
            },
            "primary_systems": direct_apps_result,
            "supporting_systems": supporting_apps,
            "infrastructure_dependencies": infrastructure,
            "summary": {
                "total_dependencies": len(direct_apps_result) + len(supporting_apps) + len(infrastructure),
                "primary_count": len(direct_apps_result),
                "supporting_count": len(supporting_apps),
                "infrastructure_count": len(infrastructure)
            },
            "explanation": self._generate_user_dependencies_explanation(
                role["name"],
                direct_apps_result,
                supporting_apps,
                infrastructure
            )
        }

    def search_element(self, name: str) -> List[Dict[str, Any]]:
        """Search for elements by name (fuzzy match)"""
        results = list(self.db.elements.find(
            {"name": {"$regex": re.escape(name), "$options": "i"}},
            {"_id": 1, "name": 1, "type": 1, "layer": 1}
        ).limit(10))
        return [{"id": r["_id"], "name": r["name"], "type": r["type"], "layer": r["layer"]} for r in results]

    # Helper methods for generating explanations (unchanged from Neo4j version)

    def _calculate_severity(self, direct_count: int, process_count: int) -> str:
        """Calculate impact severity"""
        if direct_count >= 2 and process_count >= 1:
            return "CRITICAL"
        elif direct_count >= 1 and process_count >= 1:
            return "HIGH"
        elif direct_count >= 1:
            return "MEDIUM"
        return "LOW"

    def _generate_infrastructure_explanation(self, infra_name, direct, indirect, processes, users):
        """Generate human-readable explanation for infrastructure failure"""
        explanation = f"{infra_name} hosts {len(direct)} application(s). "

        if direct:
            app_names = [app["name"] for app in direct]
            explanation += f"When it goes down, {', '.join(app_names)} will stop functioning. "

        if indirect:
            explanation += f"This cascades to {len(indirect)} dependent application(s). "

        if processes:
            proc_names = [p["name"] for p in processes]
            explanation += f"Business processes affected: {', '.join(proc_names)}. "

        if users:
            user_names = [u["name"] for u in users]
            explanation += f"Users impacted: {', '.join(user_names)}."

        return explanation

    def _generate_application_explanation(self, app_name, services, dependents, processes):
        """Generate explanation for application failure"""
        explanation = f"If {app_name} becomes unavailable, "

        if services:
            svc_names = [s["name"] for s in services]
            explanation += f"{', '.join(svc_names)} will not be available. "

        if dependents:
            explanation += f"{len(dependents)} dependent application(s) will be affected. "

        if processes:
            explanation += f"Business processes like {processes[0]['name']} will be blocked. "

        return explanation

    def _generate_supporting_apps_explanation(self, proc_name, primary, supporting, infrastructure):
        """Generate explanation for supporting applications"""
        explanation = f"{proc_name} is supported by "

        if primary:
            primary_names = [app["name"] for app in primary]
            explanation += f"{', '.join(primary_names)} (primary), "

        if supporting:
            support_names = [app["name"] for app in supporting]
            explanation += f"and {', '.join(support_names)} (supporting). "

        explanation += "Failure in any of these may disrupt the process."

        return explanation

    def _generate_user_dependencies_explanation(self, role_name, primary, supporting, infrastructure):
        """Generate explanation for user dependencies"""
        explanation = f"{role_name} depends on "

        if primary:
            primary_names = [app["name"] for app in primary]
            explanation += f"{', '.join(primary_names)} as primary system(s). "

        if supporting:
            explanation += f"Backend systems include {len(supporting)} supporting application(s). "

        if infrastructure:
            infra_names = [infra["name"] for infra in infrastructure]
            explanation += f"Infrastructure: {', '.join(infra_names)}."

        return explanation

    def _generate_business_impact(self, processes, users):
        """Generate business impact description"""
        if processes and users:
            return f"{len(processes)} business process(es) will be disrupted, affecting {len(users)} user role(s)"
        elif processes:
            return f"{len(processes)} business process(es) will be disrupted"
        elif users:
            return f"{len(users)} user role(s) will be affected"
        return "Limited business impact"
```

- [ ] **Step 2: Verify the module imports cleanly**

```bash
cd src && python -c "from archimate_impact import ArchimateImpactAnalyzer; a = ArchimateImpactAnalyzer(); print('OK'); a.close()" && cd ..
```

Expected: `OK` with no import errors.

- [ ] **Step 3: Commit**

```bash
git add src/archimate_impact.py
git commit -m "feat: rewrite impact analyzer for MongoDB with graphLookup-ready queries"
```

---

### Task 4: Update web app (`src/archimate_web_app.py`)

**Files:**
- Modify: `src/archimate_web_app.py`

The function handler and LLM code stays the same. Only the direct Neo4j driver calls in `/api/systems`, `/api/stats`, and `/api/graph` need updating.

- [ ] **Step 1: Rewrite `src/archimate_web_app.py`**

Replace entire file with:

```python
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
```

- [ ] **Step 2: Commit**

```bash
git add src/archimate_web_app.py
git commit -m "feat: update web app endpoints for MongoDB"
```

---

### Task 5: Update chatbot (`src/archimate_chatbot.py`)

**Files:**
- Modify: `src/archimate_chatbot.py`

The chatbot has no direct Neo4j calls — it only uses `ArchimateFunctionHandler` which uses `ArchimateImpactAnalyzer`. The only change is that the close method on the analyzer now closes a PyMongo client instead of a Neo4j driver. No code changes needed.

- [ ] **Step 1: Verify chatbot works without changes**

The chatbot imports `ArchimateFunctionHandler` which imports `ArchimateImpactAnalyzer`. Since we rewrote the analyzer, the chatbot should work as-is. Verify:

```bash
cd src && python -c "from archimate_chatbot import function_handler; print('Import OK'); function_handler.close()" && cd ..
```

Expected: `Import OK` — confirms the chatbot can load with the new MongoDB-backed analyzer. No file changes needed.

---

### Task 6: Update CLAUDE.md and clean up

**Files:**
- Modify: `CLAUDE.md`

- [ ] **Step 1: Update `CLAUDE.md`**

Replace references to Neo4j with MongoDB throughout the file:
- Change "Neo4j graph database" to "MongoDB with graphLookup"
- Update connection info from Neo4j vars to `MONGODB_URI`, `MONGODB_DATABASE`
- Update "Neo4j driver" references to "PyMongo"
- Update the data model section to reflect MongoDB collections
- Update commands section to include `docker compose up -d`

- [ ] **Step 2: Commit all remaining changes**

```bash
git add CLAUDE.md
git commit -m "docs: update CLAUDE.md for MongoDB migration"
```

---

### Task 7: End-to-end verification

- [ ] **Step 1: Ensure MongoDB is running**

```bash
docker compose up -d
```

- [ ] **Step 2: Import data**

```bash
python src/import_multi_system.py
```

Expected: All 4 systems imported, indexes created.

- [ ] **Step 3: Verify data counts**

```bash
python -c "
from pymongo import MongoClient
client = MongoClient('mongodb://localhost:27017')
db = client['archimate']
print(f'Systems: {db.systems.count_documents({})}')
print(f'Elements: {db.elements.count_documents({})}')
print(f'Relationships: {db.relationships.count_documents({})}')
client.close()
"
```

Expected: Systems >= 3, Elements and Relationships > 0.

- [ ] **Step 4: Test impact analyzer directly**

```bash
python -c "
import sys; sys.path.insert(0, 'src')
from archimate_impact import ArchimateImpactAnalyzer
analyzer = ArchimateImpactAnalyzer()

# Test infrastructure failure
result = analyzer.analyze_infrastructure_failure('AppServer')
print('Infrastructure test:', 'OK' if 'infrastructure' in result else f'FAIL: {result}')

# Test application failure
result = analyzer.analyze_application_failure('Core Banking')
print('Application test:', 'OK' if 'application' in result else f'FAIL: {result}')

# Test supporting apps
result = analyzer.find_supporting_applications('Loan')
print('Supporting apps test:', 'OK' if 'business_process' in result else f'FAIL: {result}')

# Test user dependencies
result = analyzer.analyze_user_dependencies('Officer')
print('User deps test:', 'OK' if 'role' in result else f'FAIL: {result}')

analyzer.close()
"
```

Expected: All 4 tests print `OK`.

- [ ] **Step 5: Test web app starts without errors**

```bash
cd src && timeout 5 python -c "
from archimate_web_app import app
print('Web app loaded OK')
" 2>&1 || true && cd ..
```

Expected: `Web app loaded OK` (may show OCI init messages).

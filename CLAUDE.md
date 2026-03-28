# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

ArchiMate impact analysis system: MongoDB (with `graphLookup` capability) + OCI Generative AI (Cohere Command) for natural language querying of enterprise architecture dependencies. Answers questions like "What happens if AppServer-01 goes down?" by traversing ArchiMate relationship graphs stored in MongoDB collections.

## Commands

```bash
# Start MongoDB (requires Docker)
docker compose up -d

# Import architecture data (clears existing, imports all systems)
python src/import_multi_system.py

# Run web interface (FastAPI, http://localhost:8080)
python src/archimate_web_app.py

# Run CLI chatbot
python src/archimate_chatbot.py

# Verify OCI connection
python check_oci.py
```

No test framework is configured. Verification scripts: `check_oci.py`, `debug_oci.py`, `test_oci_llm.py`.

## Architecture

### Query Flow

```
User Question → Prompt Template (with function definitions)
  → OCI LLM (Cohere Chat, temp=0.1)
  → JSON: {"function": "name", "arguments": {...}}
  → ArchimateFunctionHandler.execute_function()
  → ArchimateImpactAnalyzer → MongoDB aggregation/find queries
  → Structured result with severity + explanation
```

The system uses **prompt-based function calling** (not native tool use). The LLM is instructed via a template to return JSON selecting one of four analysis functions. JSON extraction must handle markdown code blocks — always use the `extract_json()` pattern from `archimate_chatbot.py`.

### Core Components

- **`src/archimate_impact.py`** — Core analysis engine using PyMongo. Four functions that traverse MongoDB collections: `analyze_infrastructure_failure`, `analyze_application_failure`, `find_supporting_applications`, `analyze_user_dependencies`. Helper methods `_find_sources_by_rel_type` and `_find_targets_by_rel_type` encapsulate relationship traversal. Each function returns structured results with severity (CRITICAL/HIGH/MEDIUM/LOW) and explanation text.
- **`src/archimate_function_handler.py`** — Routes LLM function call JSON to the appropriate analyzer method.
- **`src/oci_llm.py`** — OCI Generative AI wrapper using `CohereChatRequest` + `ChatDetails`. Timeout: (10s connect, 240s read), no retry strategy.
- **`src/archimate_chatbot.py`** — CLI interface with numbered example shortcuts.
- **`src/archimate_web_app.py`** — FastAPI with REST endpoints (`/api/analyze`, `/api/systems`, `/api/stats`, `/api/graph`).
- **`src/import_multi_system.py`** — Imports JSON files from `data/` into MongoDB collections.

### MongoDB Data Model

**Three collections:**

- **`systems`** — `{_id: system_id, name: "System Name"}`. Boundary containers.
- **`elements`** — `{_id: node_id, name, type, layer, category, description, system_id}`. Architecture components.
- **`relationships`** — `{source, target, type, system_id}`. Directed edges between elements.

**Layers:** Technology (servers/DBs), Application (apps/services), Business (processes/roles).

**Relationship types:** `AssignedTo` (app → infra), `ServingRelationship` (dependencies), `RealizationRelationship` (app → service), `AccessRelationship` (app → data), `UsedBy` (role → app).

Relationship direction matters — `source` and `target` fields define the edge direction.

### Legacy / Experimental Code (not in production)

- `src/chatbot.py`, `src/web_app.py` — Old BizzObject-based system (pre-ArchiMate)
- `src/import_data.py`, `src/import_load_data.py` — Old import scripts
- `src/hybrid_search.py`, `src/generate_embeddings.py`, `src/oci_embeddings.py` — Embedding/vector search scaffolding, not integrated
- `main.py` — Empty placeholder

## Key Conventions

- **MongoDB queries:** Use `$regex` with `$options: "i"` for case-insensitive name matching. Filter by `system_id` to avoid cross-system name collisions. Use `$lookup` / `$graphLookup` for join and traversal operations.
- **Import pattern:** Scripts in `src/` use `sys.path.insert(0, os.path.dirname(__file__))` for relative imports.
- **Environment:** All config via `.env` (see `env.sample`). Required: `MONGODB_URI`, `MONGODB_DATABASE`, `OCI_CONFIG_PATH`, `OCI_PROFILE`, `OCI_LLM_ENDPOINT`, `OCI_LLM_MODEL_ID`, `OCI_COMPARTMENT_ID`.
- **Data format:** `data/*.json` files follow `{system_id, system_name, nodes[], relationships[]}` structure. Nodes have `id`, `name`, `type`, `layer`, `category`. Relationships have `source`, `target`, `type`.

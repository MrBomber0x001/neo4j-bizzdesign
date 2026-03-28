# Neo4j to MongoDB Migration Design

## Overview

Replace Neo4j with MongoDB as the graph data store for the ArchiMate impact analysis system. Use MongoDB's `graphLookup` aggregation stage for multi-hop graph traversals. All other components (OCI LLM, function calling, web UI, CLI) remain unchanged.

## Motivation

Remove Neo4j dependency in favor of MongoDB, simplifying the infrastructure stack while retaining graph traversal capabilities via `graphLookup`.

## Data Model

### Collection: `systems`

```json
{
  "_id": "banking",
  "name": "Core Banking System"
}
```

### Collection: `elements`

```json
{
  "_id": "unique-id",
  "name": "CoreBankingServer-01",
  "type": "TechnologyNode",
  "layer": "Technology",
  "category": "Infrastructure",
  "description": "Main banking server",
  "system_id": "banking"
}
```

### Collection: `relationships`

```json
{
  "source": "node-id-1",
  "target": "node-id-2",
  "type": "AssignedTo"
}
```

### Indexes

- `elements`: `{name: 1}`, `{system_id: 1}`, `{layer: 1}`, `{type: 1}`
- `relationships`: `{source: 1}`, `{target: 1}`, `{type: 1}`, compound `{source: 1, type: 1}`
- `systems`: `{_id: 1}` (default)

## Graph Traversal Strategy

### Direct Lookups (single hop)

Use `$lookup` to join elements with relationships:

```javascript
db.elements.aggregate([
  { $match: { name: { $regex: "name", $options: "i" }, layer: "Technology" } },
  { $lookup: { from: "relationships", localField: "_id", foreignField: "target", as: "incoming_rels" } },
  { $unwind: "$incoming_rels" },
  { $match: { "incoming_rels.type": "AssignedTo" } },
  { $lookup: { from: "elements", localField: "incoming_rels.source", foreignField: "_id", as: "source_element" } }
])
```

### Multi-hop Traversals

Use `$graphLookup` on the `relationships` collection for transitive dependency chains:

```javascript
db.relationships.aggregate([
  { $match: { source: elementId } },
  { $graphLookup: {
      from: "relationships",
      startWith: "$target",
      connectFromField: "target",
      connectToField: "source",
      as: "chain",
      maxDepth: 3,
      restrictSearchWithMatch: { type: { $in: ["ServingRelationship", "RealizationRelationship"] } }
  }}
])
```

### Query Pattern Mapping

| Neo4j Pattern | MongoDB Equivalent |
|---|---|
| `MATCH (a)<-[:AssignedTo]-(b)` | `$lookup` on relationships where `target=a._id`, filter `type="AssignedTo"`, then `$lookup` source elements |
| `MATCH path = (a)-[:REL*1..3]->(b)` | `$graphLookup` with `maxDepth: 3` and `restrictSearchWithMatch` |
| `WHERE toLower(n.name) CONTAINS toLower($name)` | `$match: { name: { $regex: name, $options: "i" } }` |
| `WHERE n.system_id = $system_id` | `$match: { system_id: system_id }` |

## Infrastructure

### Docker Compose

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

### Environment Variables

Replace Neo4j vars with:

```env
MONGODB_URI=mongodb://localhost:27017
MONGODB_DATABASE=archimate
```

Remove: `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, `NEO4J_DATABASE`, `AURA_INSTANCEID`, `AURA_INSTANCENAME`.

## Files Changed

| File | Change Type | Description |
|---|---|---|
| `docker-compose.yml` | New | MongoDB service definition |
| `requirements.txt` | Modify | Replace `neo4j` with `pymongo` |
| `env.sample` | Modify | Replace Neo4j vars with MongoDB vars |
| `src/archimate_impact.py` | Rewrite | Replace Neo4j driver with PyMongo, rewrite all Cypher queries as aggregation pipelines |
| `src/import_multi_system.py` | Rewrite | Replace Neo4j import with PyMongo `insert_many` + index creation |
| `src/archimate_web_app.py` | Modify | Replace Neo4j driver with PyMongo for graph/stats/systems endpoints |
| `src/archimate_chatbot.py` | Minor | Update connection setup (PyMongo instead of Neo4j driver) |
| `src/archimate_function_handler.py` | No change | Routes to analyzer, no DB access |
| `src/oci_llm.py` | No change | LLM wrapper, no DB dependency |
| `CLAUDE.md` | Update | Reflect new MongoDB architecture |

## Files Unchanged

- `src/oci_llm.py` — LLM integration
- `src/archimate_function_handler.py` — function routing
- `templates/archimate_index.html` — web UI
- `data/*.json` — architecture data files (import reads same format)

## Severity Calculation

Preserved as-is from current implementation. Based on impact counts:
- CRITICAL: 2+ direct apps + 1+ business processes
- HIGH: 1+ direct apps + 1+ business processes
- MEDIUM: 1+ direct apps
- LOW: no direct apps affected

## Testing

- Import data via `python src/import_multi_system.py` and verify collections populated
- Run CLI chatbot and test all four analysis functions
- Run web app and verify `/api/graph`, `/api/stats`, `/api/systems`, `/api/analyze`
- Verify `graphLookup` traversals return same results as Neo4j Cypher queries

# ArchiMate Impact Analysis System

Enterprise Architecture impact analysis using ArchiMate models in Neo4j with OCI Generative AI for natural language querying.

## What It Does

Analyzes downstream/upstream dependencies and business impacts when infrastructure or applications fail. Ask questions like:

- "What happens if AppServer-01 goes down?"
- "Which applications support Loan Application Processing?"
- "What systems does a Loan Officer depend on?"

## Quick Start

### Prerequisites

- Python 3.8+
- Neo4j database running
- OCI account with Generative AI access

### Setup

1. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

2. **Configure environment**  
   Create `.env` file:

   ```env
   NEO4J_URI=
   NEO4J_USERNAME=neo4j
   NEO4J_PASSWORD=your_password

   OCI_CONFIG_PATH=~/.oci/config
   OCI_PROFILE=DEFAULT
   OCI_LLM_ENDPOINT=your_oci_endpoint
   OCI_LLM_MODEL_ID=your_model_ocid
   OCI_COMPARTMENT_ID=your_compartment_ocid
   ```

3. **Import architecture data**
   ```bash
   python src/import_multi_system.py
   ```

### Run

**CLI Chatbot:**

```bash
python src/archimate_chatbot.py
```

**Web Interface:**

```bash
python src/archimate_web_app.py
# Open http://localhost:8000
```

## Architecture

The system uses a 3-layer architecture:

- **Client Layer**: CLI chatbot or FastAPI web interface
- **Logic Layer**: OCI LLM for natural language → Neo4j graph queries
- **Data Layer**: Neo4j graph with ArchiMate elements and relationships

## Key Features

- **Multi-system support**: Analyze multiple architectural systems (banking, healthcare, e-commerce)
- **Impact analysis**: Infrastructure failures, application dependencies, business process impacts
- **Natural language**: Ask questions in plain English
- **Real-time**: WebSocket support for streaming responses

## Project Structure

```
src/
├── archimate_chatbot.py          # CLI interface
├── archimate_web_app.py          # FastAPI web interface
├── archimate_function_handler.py # Function routing
├── archimate_impact.py           # Core analysis logic
├── oci_llm.py                    # OCI LLM wrapper
└── import_multi_system.py        # Data import

data/
├── banking_architecture.json
├── healthcare_architecture.json
└── ecommerce_architecture.json

templates/
├── archimate_index.html          # Web UI
└── index.html
```

## Data Model

**Neo4j nodes:**

- `System`: Architectural system boundaries
- `ArchimateElement`: Infrastructure, applications, business processes, roles

**Key relationships:**

- `AssignedTo`: Apps/data → infrastructure
- `ServingRelationship`: Service dependencies
- `RealizationRelationship`: Apps → services
- `AccessRelationship`: Apps → data
- `UsedBy`: Roles → applications

## Development

**Verify OCI connection:**

```bash
python check_oci.py
```

## License

MIT

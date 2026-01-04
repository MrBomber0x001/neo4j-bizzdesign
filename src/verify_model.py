from neo4j import GraphDatabase
import os
from dotenv import load_dotenv

load_dotenv()

driver = GraphDatabase.driver(
    os.getenv('NEO4J_URI'),
    auth=(os.getenv('NEO4J_USERNAME'), os.getenv('NEO4J_PASSWORD'))
)

print("🔍 Verifying Loan Architecture Model\n")
print("=" * 80)

queries = [
    {
        "title": "All Technology Infrastructure",
        "query": """
            MATCH (n:ArchimateElement)
            WHERE n.layer = 'Technology'
            RETURN n.name as name, n.type as type, n.description as description
        """
    },
    {
        "title": "All Applications",
        "query": """
            MATCH (n:ArchimateElement)
            WHERE n.layer = 'Application'
            RETURN n.name as name, n.type as type, n.category as category
        """
    },
    {
        "title": "Applications Deployed on AppServer-01",
        "query": """
            MATCH (app:ArchimateElement)-[:AssignedTo]->(server:ArchimateElement {name: 'AppServer-01'})
            RETURN app.name as application, app.type as type
        """
    },
    {
        "title": "Loan Management System Dependencies",
        "query": """
            MATCH (lms:ArchimateElement {name: 'Loan Management System'})-[r]->(dep)
            RETURN dep.name as depends_on, type(r) as relationship, dep.layer as layer
        """
    },
    {
        "title": "Business Processes and Supporting Applications",
        "query": """
            MATCH (svc:ArchimateElement)-[:ServingRelationship]->(proc:ArchimateElement)
            WHERE proc.type = 'BusinessProcess'
            RETURN proc.name as process, collect(svc.name) as supporting_services
        """
    },
    {
        "title": "Complete Dependency Chain: AppServer-01 → Applications → Business",
        "query": """
            MATCH path = (server:ArchimateElement {name: 'AppServer-01'})<-[:AssignedTo]-(app)-[:RealizationRelationship]->(svc)-[:ServingRelationship]->(proc)
            RETURN server.name as infrastructure,
                   app.name as application,
                   svc.name as service,
                   proc.name as business_process
        """
    }
]

with driver.session() as session:
    for i, test in enumerate(queries, 1):
        print(f"\n{i}. {test['title']}")
        print("─" * 80)

        result = session.run(test['query'])
        records = list(result)

        if not records:
            print("  (No results)")
        else:
            for record in records:
                items = [f"{k}: {v}" for k, v in record.items()]
                print(f"  • {' | '.join(items)}")

driver.close()
print("\n" + "=" * 80)
print("✅ Verification complete!\n")

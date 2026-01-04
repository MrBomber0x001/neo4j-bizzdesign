from neo4j import GraphDatabase
import json
import os
from dotenv import load_dotenv
from pathlib import Path

load_dotenv()


class MultiSystemImporter:
    def __init__(self):
        self.driver = GraphDatabase.driver(
            os.getenv('NEO4J_URI'),
            auth=(os.getenv('NEO4J_USERNAME'), os.getenv('NEO4J_PASSWORD'))
        )

    def close(self):
        self.driver.close()

    def clear_all(self):
        """Clear all data"""
        with self.driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")
            print("✅ Cleared all existing data")

    def import_system(self, file_path: str):
        """Import a single system architecture"""
        with open(file_path, 'r') as f:
            data = json.load(f)

        system_id = data.get('system_id', 'unknown')
        system_name = data.get('system_name', 'Unknown System')

        print(f"\n📦 Importing: {system_name} ({system_id})")

        with self.driver.session() as session:
            # Create system node
            session.run("""
                MERGE (s:System {id: $system_id})
                SET s.name = $system_name
            """, system_id=system_id, system_name=system_name)

            # Import nodes
            for node in data['nodes']:
                session.run("""
                    CREATE (n:ArchimateElement:Node)
                    SET n.id = $id,
                        n.name = $name,
                        n.type = $type,
                        n.layer = $layer,
                        n.category = $category,
                        n.description = $description,
                        n.system_id = $system_id
                    WITH n
                    MATCH (s:System {id: $system_id})
                    CREATE (n)-[:BELONGS_TO]->(s)
                """,
                            id=node['id'],
                            name=node['name'],
                            type=node['type'],
                            layer=node['layer'],
                            category=node.get('category', ''),
                            description=node.get('description', ''),
                            system_id=system_id
                            )

            print(f"   ✅ Created {len(data['nodes'])} nodes")

            # Import relationships
            for rel in data['relationships']:
                session.run(f"""
                    MATCH (source:ArchimateElement {{id: $source, system_id: $system_id}})
                    MATCH (target:ArchimateElement {{id: $target, system_id: $system_id}})
                    CREATE (source)-[:{rel['type']}]->(target)
                """,
                            source=rel['source'],
                            target=rel['target'],
                            system_id=system_id
                            )

            print(f"   ✅ Created {len(data['relationships'])} relationships")

        print(f"✅ Imported {system_name}")

    def create_indexes(self):
        """Create indexes for better query performance"""
        with self.driver.session() as session:
            session.run(
                "CREATE INDEX IF NOT EXISTS FOR (n:ArchimateElement) ON (n.id)")
            session.run(
                "CREATE INDEX IF NOT EXISTS FOR (n:ArchimateElement) ON (n.name)")
            session.run(
                "CREATE INDEX IF NOT EXISTS FOR (n:ArchimateElement) ON (n.system_id)")
            session.run("CREATE INDEX IF NOT EXISTS FOR (s:System) ON (s.id)")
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

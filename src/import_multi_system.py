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

        # Import relationships (handle both source/target and from/to formats)
        rels = []
        for rel in data['relationships']:
            rels.append({
                "source": rel.get('source') or rel.get('from'),
                "target": rel.get('target') or rel.get('to'),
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
        "healthcare_architecture.json",
        "old/loan_architecture.json",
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

import json
from neo4j import GraphDatabase
from dotenv import load_dotenv
import os

load_dotenv()


class BizzDesignImporter:
    def __init__(self, uri, username, password):
        self.driver = GraphDatabase.driver(uri, auth=(username, password))

    def close(self):
        self.driver.close()

    def import_objects(self, objects_file):
        """Import objects with type as label"""
        with open(objects_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

        with self.driver.session() as session:
            for obj in data.get('_items', []):
                # Extract type and convert to valid Neo4j label (remove special chars)
                obj_type = obj['type'].replace(':', '_').replace('-', '_')
                name_en = obj.get('objectName', {}).get('en', '') or \
                    obj.get('objectName', {}).get('neutral', '')

                # Create node with dynamic label based on type
                session.run(f"""
                    MERGE (n:BizzObject {{id: $id}})
                    SET n:{obj_type},
                        n.type = $type,
                        n.name = $name_en,
                        n.updatedAt = $updatedAt
                """,
                    id=obj['id'],
                    type=obj['type'],
                    name_en=name_en,
                    updatedAt=obj['updatedAt']
                )
        print(f"✅ Imported {len(data.get('_items', []))} objects")

    def import_relations(self, relations_file):
        """Import relations with proper type handling"""
        with open(relations_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

        with self.driver.session() as session:
            for rel in data.get('_items', []):
                # Clean relation type for Neo4j
                rel_type = rel['relationType'].replace(
                    ':', '_').replace('-', '_')

                session.run(f"""
                    MATCH (from:BizzObject {{id: $fromId}})
                    MATCH (to:BizzObject {{id: $toId}})
                    MERGE (from)-[r:{rel_type} {{relationId: $relationId}}]->(to)
                    SET r.relationType = $relationType,
                        r.relationName = $relationName_en,
                        r.fromType = $fromType,
                        r.toType = $toType,
                        r.updatedAt = $updatedAt
                """,
                            fromId=rel['fromId'],
                            toId=rel['toId'],
                            relationId=rel['relationId'],
                            relationType=rel['relationType'],
                            relationName_en=rel['relationName'].get('en', ''),
                            fromType=rel['fromType'],
                            toType=rel['toType'],
                            updatedAt=rel['updatedAt']
                            )
        print(f"✅ Imported {len(data.get('_items', []))} relations")

    def create_indexes(self):
        """Create indexes for better performance"""
        with self.driver.session() as session:
            session.run(
                "CREATE INDEX bizzobject_id IF NOT EXISTS FOR (n:BizzObject) ON (n.id)")
            session.run(
                "CREATE INDEX bizzobject_type IF NOT EXISTS FOR (n:BizzObject) ON (n.type)")
            session.run(
                "CREATE INDEX bizzobject_name IF NOT EXISTS FOR (n:BizzObject) ON (n.name)")
        print("✅ Created indexes")


# Usage
importer = BizzDesignImporter(
    os.getenv('NEO4J_URI'),
    os.getenv('NEO4J_USERNAME'),
    os.getenv('NEO4J_PASSWORD')
)

importer.create_indexes()
importer.import_objects('data/objects.json')
importer.import_relations('data/relations.json')
importer.close()

print("\n🎉 Import complete!")

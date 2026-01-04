from neo4j import GraphDatabase
import json
import os
from dotenv import load_dotenv

load_dotenv()

driver = GraphDatabase.driver(
    os.getenv('NEO4J_URI'),
    auth=(os.getenv('NEO4J_USERNAME'), os.getenv('NEO4J_PASSWORD'))
)

print("🔄 Loading loan architecture data...")

# Load JSON data
with open('data/loan_architecture.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

print(
    f"📊 Found {len(data['nodes'])} nodes and {len(data['relationships'])} relationships\n")

with driver.session() as session:
    # Clear existing data (optional)
    print("🗑️  Clearing existing data...")
    session.run("MATCH (n:ArchimateElement) DETACH DELETE n")

    # Create nodes
    print("📦 Creating nodes...")
    for i, node in enumerate(data['nodes'], 1):
        session.run("""
            CREATE (n:ArchimateElement)
            SET n.id = $id,
                n.name = $name,
                n.type = $type,
                n.layer = $layer,
                n.category = $category,
                n.description = $description
        """, **node)

        if i % 5 == 0:
            print(f"  Created {i}/{len(data['nodes'])} nodes...")

    print(f"✅ Created {len(data['nodes'])} nodes\n")

    # Create relationships
    print("🔗 Creating relationships...")
    for i, rel in enumerate(data['relationships'], 1):
        session.run(f"""
            MATCH (from:ArchimateElement {{id: $from}})
            MATCH (to:ArchimateElement {{id: $to}})
            CREATE (from)-[r:{rel['type']}]->(to)
            SET r.description = $description
        """, **rel)

        if i % 5 == 0:
            print(
                f"  Created {i}/{len(data['relationships'])} relationships...")

    print(f"✅ Created {len(data['relationships'])} relationships\n")

    # Create indexes for performance
    print("🔧 Creating indexes...")
    session.run(
        "CREATE INDEX archimate_id IF NOT EXISTS FOR (n:ArchimateElement) ON (n.id)")
    session.run(
        "CREATE INDEX archimate_name IF NOT EXISTS FOR (n:ArchimateElement) ON (n.name)")
    session.run(
        "CREATE INDEX archimate_layer IF NOT EXISTS FOR (n:ArchimateElement) ON (n.layer)")
    session.run(
        "CREATE INDEX archimate_type IF NOT EXISTS FOR (n:ArchimateElement) ON (n.type)")
    print("✅ Indexes created\n")

# Verify import
with driver.session() as session:
    stats = session.run("""
        MATCH (n:ArchimateElement)
        RETURN n.layer as layer, count(n) as count
        ORDER BY layer
    """).data()

    print("📊 Import Summary:")
    print("─" * 40)
    for stat in stats:
        print(f"  {stat['layer']:20} : {stat['count']:3} nodes")
    print("─" * 40)

    total = session.run(
        "MATCH (n:ArchimateElement) RETURN count(n) as count").single()["count"]
    rel_count = session.run(
        "MATCH ()-[r]->() RETURN count(r) as count").single()["count"]

    print(f"\n  Total Nodes         : {total}")
    print(f"  Total Relationships : {rel_count}")

driver.close()
print("\n🎉 Import complete!\n")

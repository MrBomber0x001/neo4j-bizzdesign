from oci_embeddings import OCIEmbeddings
from neo4j import GraphDatabase
import os
from dotenv import load_dotenv
import sys

# Add src directory to path to import oci_embeddings
sys.path.insert(0, os.path.dirname(__file__))

load_dotenv()

driver = GraphDatabase.driver(
    os.getenv('NEO4J_URI'),
    auth=(os.getenv('NEO4J_USERNAME'), os.getenv('NEO4J_PASSWORD'))
)

print("🔄 Initializing OCI Embeddings...")
embeddings = OCIEmbeddings()
embedding_dimension = embeddings.dimension

print(f"\n📊 Starting embedding generation...")
print(f"   Dimension: {embedding_dimension}\n")

with driver.session() as session:
    # Get all objects
    result = session.run("""
        MATCH (n:BizzObject) 
        WHERE n.name IS NOT NULL AND n.name <> ''
        RETURN n.id as id, n.name as name, n.type as type
    """)

    records = list(result)
    print(f"📊 Found {len(records)} objects to embed\n")

    # Prepare texts for batch processing
    texts = []
    ids = []
    for record in records:
        text = f"{record['type']}: {record['name']}"
        texts.append(text)
        ids.append(record['id'])

    # Generate embeddings in batch
    print("🚀 Generating embeddings using OCI...\n")
    all_embeddings = embeddings.embed_documents(texts)

    # Store embeddings
    print(f"\n💾 Storing {len(all_embeddings)} embeddings in Neo4j...")
    for i, (node_id, embedding, text) in enumerate(zip(ids, all_embeddings, texts)):
        session.run("""
            MATCH (n:BizzObject {id: $id})
            SET n.embedding = $embedding,
                n.embedding_text = $text
        """, id=node_id, embedding=embedding, text=text)

        if (i + 1) % 5 == 0:
            print(f"  Stored {i + 1}/{len(ids)} embeddings...")

print(f"\n✅ Stored all {len(ids)} embeddings")

# Create vector index
print("\n🔧 Creating vector index...")
with driver.session() as session:
    try:
        session.run(f"""
            CREATE VECTOR INDEX bizzobject_embeddings IF NOT EXISTS
            FOR (n:BizzObject) ON (n.embedding)
            OPTIONS {{indexConfig: {{
                `vector.dimensions`: {embedding_dimension},
                `vector.similarity_function`: 'cosine'
            }}}}
        """)
        print("✅ Vector index created")
    except Exception as e:
        print(f"ℹ️  Vector index info: {e}")

driver.close()
print(
    f"\n🎉 Successfully generated embeddings for {len(ids)} objects using OCI!\n")

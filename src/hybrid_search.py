from neo4j import GraphDatabase
from langchain_openai import OpenAIEmbeddings
import os
from dotenv import load_dotenv

load_dotenv()


class HybridSearch:
    def __init__(self, uri, username, password):
        self.driver = GraphDatabase.driver(uri, auth=(username, password))
        self.embeddings = OpenAIEmbeddings()

    def close(self):
        self.driver.close()

    def semantic_search(self, query_text, k=5):
        """Search using vector similarity"""
        query_embedding = self.embeddings.embed_query(query_text)

        with self.driver.session() as session:
            result = session.run("""
                CALL db.index.vector.queryNodes('bizzobject_embeddings', $k, $embedding)
                YIELD node, score
                RETURN node.id as id, node.name as name, node.type as type, score
                ORDER BY score DESC
            """, k=k, embedding=query_embedding)

            return [dict(record) for record in result]

    def graph_traversal(self, node_id, depth=2):
        """Get neighbors of a node up to depth"""
        with self.driver.session() as session:
            result = session.run("""
                MATCH path = (start:BizzObject {id: $node_id})-[*1..$depth]-(connected)
                RETURN start.name as start_name,
                       [rel in relationships(path) | type(rel)] as relationship_types,
                       connected.name as connected_name,
                       connected.type as connected_type
                LIMIT 20
            """, node_id=node_id, depth=depth)

            return [dict(record) for record in result]

    def hybrid_query(self, query_text, k=3, traverse_depth=1):
        """Combine semantic search with graph traversal"""
        # Step 1: Find relevant nodes semantically
        semantic_results = self.semantic_search(query_text, k)

        print(f"\n🔍 Found {len(semantic_results)} semantically similar nodes:")
        for i, res in enumerate(semantic_results, 1):
            print(
                f"  {i}. {res['name']} ({res['type']}) - Score: {res['score']:.3f}")

        # Step 2: Expand with graph traversal
        all_connections = []
        for result in semantic_results:
            connections = self.graph_traversal(result['id'], traverse_depth)
            all_connections.extend(connections)

        print(f"\n🕸️  Found {len(all_connections)} connected nodes")

        return {
            'semantic_results': semantic_results,
            'graph_connections': all_connections
        }


# Usage
searcher = HybridSearch(
    os.getenv('NEO4J_URI'),
    os.getenv('NEO4J_USERNAME'),
    os.getenv('NEO4J_PASSWORD')
)

# Example queries
queries = [
    "process tasks and steps",
    "data inputs and outputs",
    "start and end events"
]

for query in queries:
    print(f"\n{'='*80}")
    print(f"Query: {query}")
    print('='*80)

    results = searcher.hybrid_query(query, k=3, traverse_depth=1)

    print("\n📋 Sample connections:")
    for conn in results['graph_connections'][:5]:
        print(
            f"  • {conn['start_name']} → {conn['connected_name']} ({conn['connected_type']})")

searcher.close()

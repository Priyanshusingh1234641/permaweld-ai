"""
Permaweld RAG Retriever
Searches ChromaDB using natural language queries
"""
import sys
sys.path.insert(0, 'D:\\permaweld_packages')

import chromadb

CHROMA_PATH = "C:\\Users\\rajpu\\Desktop\\permaweld_ai\\rag\\chroma_db"

def get_collection():
    client = chromadb.PersistentClient(path=CHROMA_PATH)
    return client.get_or_create_collection("permaweld_data")

def search(query: str, desk: str = None, top_k: int = 5) -> str:
    """
    Find relevant data using a natural language query.
    desk = 'sales' / 'tender' / 'accounts' / None (search all)
    """
    try:
        collection = get_collection()

        # Filter by desk if specified
        where = {"desk": desk} if desk else None

        results = collection.query(
            query_texts=[query],
            n_results=min(top_k, collection.count()),
            where=where
        )

        if not results["documents"][0]:
            return "No relevant data found."

        # Format results
        output = f"🔍 Query: {query}\n"
        output += "=" * 50 + "\n"
        for i, (doc, meta) in enumerate(zip(
            results["documents"][0],
            results["metadatas"][0]
        ), 1):
            output += f"\n📌 Result {i} [{meta['desk'].upper()} - {meta['sheet']}]:\n"
            output += doc + "\n"

        return output

    except Exception as e:
        return f"Search error: {e}"

def get_summary(desk: str = None) -> str:
    """Quick summary for a desk"""
    try:
        collection = get_collection()
        total = collection.count()
        return f"📊 ChromaDB has {total} total records."
    except Exception as e:
        return f"Summary error: {e}"

if __name__ == "__main__":
    # Test queries
    print(search("outstanding payments overdue clients"))
    print(search("tender win rate ONGC", desk="sales"))
    print(search("bank OD limit utilization", desk="accounts"))
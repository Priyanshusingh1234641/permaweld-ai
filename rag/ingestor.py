"""
Permaweld RAG Ingestor
Stores Excel + PDF + Text data into ChromaDB
"""
import sys
sys.path.insert(0, 'D:\\permaweld_packages')

import os
import pandas as pd
import chromadb
from chromadb.config import Settings

# ─────────────────────────────────────────────
# ChromaDB Setup
# ─────────────────────────────────────────────
CHROMA_PATH = "C:\\Users\\rajpu\\Desktop\\permaweld_ai\\rag\\chroma_db"
EXCEL_FILES = {
    "sales":    "C:\\Users\\rajpu\\Desktop\\permaweld_ai\\data\\desk1_sales\\sales_data.xlsx",
    "tender":   "C:\\Users\\rajpu\\Desktop\\permaweld_ai\\data\\desk2_tender\\tender_data.xlsx",
    "accounts": "C:\\Users\\rajpu\\Desktop\\permaweld_ai\\data\\desk3_accounts\\accounts_data.xlsx",
}

def get_chroma_client():
    os.makedirs(CHROMA_PATH, exist_ok=True)
    return chromadb.PersistentClient(path=CHROMA_PATH)

def ingest_excel(collection, file_path, desk_name):
    """Store each row from Excel file into ChromaDB"""
    try:
        xl = pd.ExcelFile(file_path)
        count = 0
        for sheet in xl.sheet_names:
            df = pd.read_excel(file_path, sheet_name=sheet)
            df = df.fillna("N/A")
            for i, row in df.iterrows():
                text = f"Desk: {desk_name} | Sheet: {sheet} | " + \
                       " | ".join([f"{col}: {val}" for col, val in row.items()])
                doc_id = f"{desk_name}_{sheet}_{i}".replace(" ", "_")
                try:
                    collection.add(
                        documents=[text],
                        ids=[doc_id],
                        metadatas=[{
                            "desk": desk_name,
                            "sheet": sheet,
                            "row": i
                        }]
                    )
                    count += 1
                except Exception:
                    pass
        print(f"  ✅ {desk_name}: {count} records ingested from {len(xl.sheet_names)} sheets")
        return count
    except Exception as e:
        print(f"  ❌ Error ingesting {desk_name}: {e}")
        return 0

def run_ingestion():
    print("\n🚀 Permaweld RAG Ingestion Starting...")
    print("=" * 50)

    client     = get_chroma_client()
    total      = 0

    # Delete old collection if exists
    try:
        client.delete_collection("permaweld_data")
        print("🗑️  Old collection deleted")
    except:
        pass

    # Create fresh collection
    collection = client.get_or_create_collection(
        name="permaweld_data",
        metadata={"hnsw:space": "cosine"}
    )

    # Ingest all 3 desks
    for desk_name, file_path in EXCEL_FILES.items():
        if os.path.exists(file_path):
            total += ingest_excel(collection, file_path, desk_name)
        else:
            print(f"  ⚠️  File not found: {file_path}")

    print("=" * 50)
    print(f"✅ Total {total} records stored in ChromaDB!")
    print(f"📁 Location: {CHROMA_PATH}")
    return total

if __name__ == "__main__":
    run_ingestion()
"""
RAG Manager — Stores Permaweld documents in vector DB
and retrieves relevant context for queries.
"""
import chromadb
import chromadb.config
import pandas as pd
import os
from config.settings import CHROMA_PATH, COLLECTION_NAME, DESK1_FILE, DESK2_FILE, DESK3_FILE


class RAGManager:
    def __init__(self):
        os.makedirs(CHROMA_PATH, exist_ok=True)
        self.client     = None
        self.collection = None
        self._connect()

    def _connect(self):
        """Connect to ChromaDB — if tenant error occurs, reset and reconnect"""
        try:
            self.client = chromadb.PersistentClient(path=CHROMA_PATH)
            self.collection = self.client.get_or_create_collection(
                name=COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"}
            )
        except Exception as e:
            err = str(e).lower()
            if "tenant" in err or "default_tenant" in err or "could not connect" in err:
                print(f"RAG: ChromaDB tenant error — resetting DB...")
                self._reset_and_reconnect()
            else:
                print(f"RAG: Connection error — {e}")
                # Fallback: use in-memory client
                self._use_memory_client()

    def _reset_and_reconnect(self):
        """Delete old corrupt DB and create a new one"""
        import shutil
        try:
            if os.path.exists(CHROMA_PATH):
                shutil.rmtree(CHROMA_PATH)
                print(f"RAG: Old DB deleted: {CHROMA_PATH}")
            os.makedirs(CHROMA_PATH, exist_ok=True)
            self.client = chromadb.PersistentClient(path=CHROMA_PATH)
            self.collection = self.client.get_or_create_collection(
                name=COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"}
            )
            print("RAG: New DB created — data will be reingested")
            # Auto reingest
            self.ingest_all()
        except Exception as e:
            print(f"RAG: Reset failed — fallback to memory: {e}")
            self._use_memory_client()

    def _use_memory_client(self):
        """Last resort: in-memory ChromaDB (data will not persist)"""
        try:
            self.client = chromadb.Client()
            self.collection = self.client.get_or_create_collection(
                name=COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"}
            )
            print("RAG: Running in in-memory mode")
            self.ingest_all()
        except Exception as e:
            print(f"RAG: Memory client also failed — {e}")
            self.collection = None

    def _excel_to_text(self, file_path: str, desk_name: str) -> list:
        """Convert Excel file rows into text chunks"""
        chunks = []
        try:
            df = pd.read_excel(file_path)
            for i, row in df.iterrows():
                text = f"{desk_name} Record {i+1}: " + " | ".join(
                    [f"{col}: {val}" for col, val in row.items() if pd.notna(val)]
                )
                chunks.append(text)
            summary = f"{desk_name} Summary: Total {len(df)} records. Columns: {', '.join(df.columns.tolist())}"
            chunks.append(summary)
        except Exception as e:
            print(f"Error reading {file_path}: {e}")
        return chunks

    def ingest_all(self):
        """Load data from all three desks into vector DB"""
        if self.collection is None:
            print("RAG: Collection unavailable, skipping ingest")
            return

        print("RAG: Starting data ingestion...")

        all_chunks, all_ids, all_metas = [], [], []

        desks = [
            (DESK1_FILE, "Desk1-Sales",    "desk1", "sales"),
            (DESK2_FILE, "Desk2-Tender",   "desk2", "tender"),
            (DESK3_FILE, "Desk3-Accounts", "desk3", "accounts"),
        ]

        for file_path, desk_name, desk_key, desk_type in desks:
            if os.path.exists(file_path):
                chunks = self._excel_to_text(file_path, desk_name)
                for i, chunk in enumerate(chunks):
                    all_chunks.append(chunk)
                    all_ids.append(f"{desk_key}_{i}")
                    all_metas.append({"desk": desk_key, "type": desk_type})
                print(f"  {desk_name}: {len(chunks)} chunks loaded")
            else:
                print(f"  WARNING: {file_path} not found!")

        if not all_chunks:
            print("RAG: No data found!")
            return

        try:
            existing = self.collection.get()["ids"]
            new_chunks, new_ids, new_metas = [], [], []
            for chunk, cid, meta in zip(all_chunks, all_ids, all_metas):
                if cid not in existing:
                    new_chunks.append(chunk)
                    new_ids.append(cid)
                    new_metas.append(meta)

            if new_chunks:
                # Add in batches (for large data sets)
                batch_size = 50
                for i in range(0, len(new_chunks), batch_size):
                    self.collection.add(
                        documents=new_chunks[i:i+batch_size],
                        ids=new_ids[i:i+batch_size],
                        metadatas=new_metas[i:i+batch_size]
                    )
                print(f"RAG: {len(new_chunks)} new chunks added ✅")
            else:
                print("RAG: Already up to date ✅")
        except Exception as e:
            print(f"RAG: Ingest error — {e}")

    def retrieve(self, query: str, n_results: int = 4) -> str:
        """Retrieve relevant context for a query"""
        if self.collection is None:
            return "RAG unavailable — using direct data analysis."
        try:
            total = self.collection.count()
            if total == 0:
                # Auto reingest
                self.ingest_all()
                total = self.collection.count()
            if total == 0:
                return "No data in knowledge base yet."

            results = self.collection.query(
                query_texts=[query],
                n_results=min(n_results, total)
            )
            docs = results["documents"][0]
            return "\n".join(docs)
        except Exception as e:
            return f"RAG retrieval error: {str(e)}"

    def retrieve_by_desk(self, query: str, desk: str, n_results: int = 3) -> str:
        """Retrieve context for a specific desk"""
        if self.collection is None:
            return "RAG unavailable."
        try:
            total = self.collection.count()
            if total == 0:
                return "No data in knowledge base yet."

            results = self.collection.query(
                query_texts=[query],
                n_results=min(n_results, total),
                where={"desk": desk}
            )
            docs = results["documents"][0]
            return "\n".join(docs)
        except Exception as e:
            return f"RAG retrieval error: {str(e)}"

    def force_reingest(self):
        """Manual reingest — use when data is updated"""
        if self.collection:
            try:
                self.collection.delete(where={"desk": {"$in": ["desk1", "desk2", "desk3"]}})
            except Exception:
                pass
        self.ingest_all()
        print("RAG: Force reingest complete ✅")
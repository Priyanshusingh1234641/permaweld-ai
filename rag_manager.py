"""
RAG Manager — Fixed Version
Loads data from real Excel files
- Sales 23-24, CM, PMB, Venu etc.
- billing_data.xlsx
- tender_data.xlsx
- stock_data.xlsx
- outstanding_data.xlsx
"""
import chromadb
import pandas as pd
import os

CHROMA_PATH     = r"C:\Users\rajpu\Desktop\permaweld_ai\rag\chroma"
COLLECTION_NAME = "permaweld_data"

# ── Real file paths ───────────────────────────────────────────
SALES_FILE       = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk1_sales\sales_data.xlsx"
BILLING_FILE     = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk3_accounts\billing_data.xlsx"
TENDER_FILE      = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk2_tender\tender_data.xlsx"
OUTSTANDING_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk3_accounts\outstanding_data.xlsx"
STOCK_FILE       = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock\stock_data.xlsx"

SP_SHEETS = ["CM","PMB","Venu","Vijay","Sathya","Krishna","Surender","Sarma","CTRL"]

# ── Singleton ─────────────────────────────────────────────────
_rag_instance = None

def get_rag_manager():
    global _rag_instance
    if _rag_instance is None:
        _rag_instance = RAGManager()
    return _rag_instance


class RAGManager:
    def __init__(self):
        os.makedirs(CHROMA_PATH, exist_ok=True)
        self.client     = None
        self.collection = None
        self._connect()

    def _connect(self):
        try:
            self.client     = chromadb.PersistentClient(path=CHROMA_PATH)
            self.collection = self.client.get_or_create_collection(
                name=COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"}
            )
            if self.collection.count() == 0:
                print("RAG: Collection empty — auto ingesting...")
                self.ingest_all()
        except Exception as e:
            err = str(e).lower()
            if "tenant" in err or "default_tenant" in err:
                self._reset_and_reconnect()
            else:
                print(f"RAG: Connect error — {e}")
                self._use_memory_client()

    def _reset_and_reconnect(self):
        import shutil
        try:
            if os.path.exists(CHROMA_PATH):
                shutil.rmtree(CHROMA_PATH)
            os.makedirs(CHROMA_PATH, exist_ok=True)
            self.client     = chromadb.PersistentClient(path=CHROMA_PATH)
            self.collection = self.client.get_or_create_collection(
                name=COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"}
            )
            self.ingest_all()
        except Exception as e:
            print(f"RAG: Reset failed — {e}")
            self._use_memory_client()

    def _use_memory_client(self):
        try:
            self.client     = chromadb.Client()
            self.collection = self.client.get_or_create_collection(name=COLLECTION_NAME)
            self.ingest_all()
        except Exception as e:
            print(f"RAG: Memory client failed — {e}")
            self.collection = None

    # ── Load Sales 23-24 ──────────────────────────────────────
    def _load_sales_chunks(self):
        chunks, ids, metas = [], [], []
        try:
            if not os.path.exists(SALES_FILE):
                return chunks, ids, metas

            xl = pd.ExcelFile(SALES_FILE)

            # Sales 23-24 main register
            if "Sales 23-24" in xl.sheet_names:
                df = xl.parse("Sales 23-24", header=3)
                df.columns = [str(c).strip() for c in df.columns]
                df.dropna(how="all", inplace=True)
                # Rename
                for c in df.columns:
                    cl = c.lower().strip()
                    if cl == "client name":   df.rename(columns={c:"client_name"}, inplace=True)
                    elif cl == "consignee":   df.rename(columns={c:"product"},     inplace=True)
                    elif cl == "gross total": df.rename(columns={c:"gross_total"},  inplace=True)
                if "client_name" in df.columns:
                    df = df[df["client_name"].notna()]
                    df = df[~df["client_name"].astype(str).str.lower().str.strip().isin(
                        ["grand total","total","date","client name","consignee"]
                    )]
                if "gross_total" in df.columns:
                    df["gross_total"] = pd.to_numeric(df["gross_total"], errors="coerce")

                # Summary chunk
                total_rev = df["gross_total"].sum() if "gross_total" in df.columns else 0
                total_cl  = df["client_name"].nunique() if "client_name" in df.columns else 0
                summary = f"Sales 23-24 Summary: Total Revenue Rs {total_rev:,.0f}, {total_cl} clients, {len(df)} transactions."
                chunks.append(summary); ids.append("sales_summary"); metas.append({"desk":"desk1","type":"sales"})

                # Top clients
                if "client_name" in df.columns and "gross_total" in df.columns:
                    top = df.groupby("client_name")["gross_total"].sum().nlargest(10)
                    top_text = "Top 10 Sales Clients: " + " | ".join([f"{cl}: Rs {rv:,.0f}" for cl,rv in top.items()])
                    chunks.append(top_text); ids.append("sales_top_clients"); metas.append({"desk":"desk1","type":"sales"})

                # Monthly
                if "date" in df.columns:
                    df["date"] = pd.to_datetime(df["date"], errors="coerce")
                    df["month"] = df["date"].dt.strftime("%b-%Y")
                    monthly = df.groupby("month")["gross_total"].sum()
                    monthly_text = "Monthly Sales: " + " | ".join([f"{m}: Rs {v:,.0f}" for m,v in monthly.items()])
                    chunks.append(monthly_text); ids.append("sales_monthly"); metas.append({"desk":"desk1","type":"sales"})

                # Row-wise (sample 50)
                for i, (_, row) in enumerate(df.head(50).iterrows()):
                    text = "Sales Record: " + " | ".join([f"{col}: {val}" for col,val in row.items() if pd.notna(val)])
                    chunks.append(text); ids.append(f"sales_row_{i}"); metas.append({"desk":"desk1","type":"sales"})

            # Salesperson sheets
            for sp in SP_SHEETS:
                if sp in xl.sheet_names:
                    try:
                        raw = xl.parse(sp, header=None, nrows=8)
                        hr, best = 0, 0
                        for i, row in raw.iterrows():
                            sc = sum(1 for v in row.dropna() if isinstance(v,str) and len(v.strip())>1)
                            if sc > best: best, hr = sc, i
                        df_sp = xl.parse(sp, header=hr)
                        df_sp.columns = [str(c).strip() for c in df_sp.columns]
                        df_sp.dropna(how="all", inplace=True)
                        for c in df_sp.columns:
                            cl = c.lower().strip()
                            if cl in ["client name","consignee","particulars"]: df_sp.rename(columns={c:"client_name"}, inplace=True)
                            elif cl == "gross total": df_sp.rename(columns={c:"gross_total"}, inplace=True)
                        if "client_name" in df_sp.columns:
                            df_sp = df_sp[df_sp["client_name"].notna()]
                        rev = pd.to_numeric(df_sp.get("gross_total", pd.Series()), errors="coerce").sum()
                        sp_text = f"Salesperson {sp}: {len(df_sp)} transactions, Revenue Rs {rev:,.0f}"
                        chunks.append(sp_text)
                        ids.append(f"sp_{sp.lower()}")
                        metas.append({"desk":"desk1","type":"sales"})
                    except: pass

            # Group Sales
            if "Group Sales" in xl.sheet_names:
                try:
                    raw = xl.parse("Group Sales", header=None, nrows=8)
                    hr, best = 0, 0
                    for i, row in raw.iterrows():
                        sc = sum(1 for v in row.dropna() if isinstance(v,str) and len(v.strip())>1)
                        if sc > best: best, hr = sc, i
                    df_grp = xl.parse("Group Sales", header=hr)
                    df_grp.columns = [str(c).strip() for c in df_grp.columns]
                    df_grp.dropna(how="all", inplace=True)
                    grp_text = "Group Sales Summary: " + df_grp.to_string(index=False)[:500]
                    chunks.append(grp_text); ids.append("group_sales"); metas.append({"desk":"desk1","type":"sales"})
                except: pass

        except Exception as e:
            print(f"RAG: Sales load error — {e}")
        return chunks, ids, metas

    # ── Load Billing ──────────────────────────────────────────
    def _load_billing_chunks(self):
        chunks, ids, metas = [], [], []
        try:
            from agents.accounts_agent import _load_billing
            df = _load_billing()
        except:
            try:
                df = pd.read_excel(BILLING_FILE)
            except:
                return chunks, ids, metas

        if df.empty:
            return chunks, ids, metas

        total_billed  = pd.to_numeric(df.get("invoice_amount",     pd.Series()), errors="coerce").sum()
        total_out     = pd.to_numeric(df.get("outstanding_amount",  pd.Series()), errors="coerce").sum()
        total_recv    = pd.to_numeric(df.get("payment_received",    pd.Series()), errors="coerce").sum()
        pending       = len(df[df["payment_status"].astype(str).str.lower().isin(["pending"])]) if "payment_status" in df.columns else 0

        summary = f"Billing Summary: Total Billed Rs {total_billed:,.0f}, Collected Rs {total_recv:,.0f}, Outstanding Rs {total_out:,.0f}, Pending invoices: {pending}"
        chunks.append(summary); ids.append("billing_summary"); metas.append({"desk":"desk3","type":"accounts"})

        if "client_name" in df.columns and "outstanding_amount" in df.columns:
            top = df.groupby("client_name")["outstanding_amount"].sum().nlargest(10)
            top_text = "Top Outstanding Clients: " + " | ".join([f"{cl}: Rs {amt:,.0f}" for cl,amt in top.items()])
            chunks.append(top_text); ids.append("billing_outstanding"); metas.append({"desk":"desk3","type":"accounts"})

        if "month" in df.columns and "invoice_amount" in df.columns:
            monthly = df.groupby("month")["invoice_amount"].sum()
            monthly_text = "Monthly Billing: " + " | ".join([f"{m}: Rs {v:,.0f}" for m,v in monthly.items()])
            chunks.append(monthly_text); ids.append("billing_monthly"); metas.append({"desk":"desk3","type":"accounts"})

        return chunks, ids, metas

    # ── Load Outstanding ──────────────────────────────────────
    def _load_outstanding_chunks(self):
        chunks, ids, metas = [], [], []
        try:
            from utils.outstanding_loader import load_outstanding
            data   = load_outstanding()
            out_df = data.get("sheet1", pd.DataFrame())
        except:
            return chunks, ids, metas

        if out_df.empty:
            return chunks, ids, metas

        total = pd.to_numeric(out_df.get("total_outstanding", pd.Series()), errors="coerce").sum()
        critical = len(out_df[out_df["aging_category"].str.contains("Critical",na=False)]) if "aging_category" in out_df.columns else 0

        summary = f"Outstanding Summary: Total Rs {total:,.0f}, Critical clients (360+ days): {critical}"
        chunks.append(summary); ids.append("outstanding_summary"); metas.append({"desk":"desk3","type":"accounts"})

        for i, (_, row) in enumerate(out_df.head(20).iterrows()):
            text = "Outstanding Record: " + " | ".join([f"{col}: {val}" for col,val in row.items() if pd.notna(val)])
            chunks.append(text); ids.append(f"outstanding_row_{i}"); metas.append({"desk":"desk3","type":"accounts"})

        return chunks, ids, metas

    # ── Load Tender ───────────────────────────────────────────
    def _load_tender_chunks(self):
        chunks, ids, metas = [], [], []
        try:
            from utils.tender_loader import load_tender_data
            td = load_tender_data()
            frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
            if not frames: return chunks, ids, metas
            df = pd.concat(frames, ignore_index=True)
        except:
            return chunks, ids, metas

        total_val = pd.to_numeric(df.get("tender_value", pd.Series()), errors="coerce").sum()
        po_recv   = 0
        if "po_status" in df.columns:
            po_recv = len(df[df["po_status"].astype(str).str.lower().str.contains("order received|received", na=False)])

        summary = f"Tender Summary: {len(df)} tenders, Total Value Rs {total_val:,.0f}, PO Received: {po_recv}, PO Pending: {len(df)-po_recv}"
        chunks.append(summary); ids.append("tender_summary"); metas.append({"desk":"desk2","type":"tender"})

        for i, (_, row) in enumerate(df.head(30).iterrows()):
            text = "Tender Record: " + " | ".join([f"{col}: {val}" for col,val in row.items() if pd.notna(val)])
            chunks.append(text); ids.append(f"tender_row_{i}"); metas.append({"desk":"desk2","type":"tender"})

        return chunks, ids, metas

    # ── Load Stock ────────────────────────────────────────────
    def _load_stock_chunks(self):
        chunks, ids, metas = [], [], []
        try:
            from utils.stock_loader import get_stock_summary, get_combined_stock_df
            summ = get_stock_summary()
            df   = get_combined_stock_df()
        except:
            return chunks, ids, metas

        oos = len(summ.get("out_of_stock", []))
        low = len(summ.get("low_stock",    []))
        summary = f"Stock Summary: Total Products {summ.get('total_products',0)}, Out of Stock: {oos}, Low Stock: {low}"
        chunks.append(summary); ids.append("stock_summary"); metas.append({"desk":"desk1","type":"stock"})

        if oos > 0:
            oos_text = "Out of Stock Products: " + " | ".join([f"{i['category']} - {i['product']}" for i in summ["out_of_stock"]])
            chunks.append(oos_text); ids.append("stock_oos"); metas.append({"desk":"desk1","type":"stock"})

        if not df.empty and "product" in df.columns and "balance" in df.columns:
            df["balance"] = pd.to_numeric(df["balance"], errors="coerce").fillna(0)
            top_bal = df.nlargest(10,"balance")[["product","balance","category"]]
            bal_text = "Top Stock Balances: " + " | ".join([f"{r['product']} ({r['category']}): {r['balance']:.0f}" for _,r in top_bal.iterrows()])
            chunks.append(bal_text); ids.append("stock_balances"); metas.append({"desk":"desk1","type":"stock"})

        return chunks, ids, metas

    # ── Ingest All ────────────────────────────────────────────
    def ingest_all(self):
        if self.collection is None:
            return
        print("RAG: Ingesting real data...")

        all_chunks, all_ids, all_metas = [], [], []

        for loader in [
            self._load_sales_chunks,
            self._load_billing_chunks,
            self._load_outstanding_chunks,
            self._load_tender_chunks,
            self._load_stock_chunks,
        ]:
            try:
                c, i, m = loader()
                all_chunks.extend(c)
                all_ids.extend(i)
                all_metas.extend(m)
            except Exception as e:
                print(f"RAG: Loader error — {e}")

        if not all_chunks:
            print("RAG: No data to ingest")
            return

        try:
            existing = set(self.collection.get()["ids"])
            new_chunks = [c for c,i in zip(all_chunks,all_ids) if i not in existing]
            new_ids    = [i for i in all_ids    if i not in existing]
            new_metas  = [m for m,i in zip(all_metas,all_ids) if i not in existing]

            if new_chunks:
                batch_size = 50
                for i in range(0, len(new_chunks), batch_size):
                    self.collection.add(
                        documents=new_chunks[i:i+batch_size],
                        ids=new_ids[i:i+batch_size],
                        metadatas=new_metas[i:i+batch_size]
                    )
                print(f"RAG: {len(new_chunks)} chunks ingested ✅")
            else:
                print("RAG: Already up to date ✅")
        except Exception as e:
            print(f"RAG: Ingest error — {e}")

    # ── Retrieve ──────────────────────────────────────────────
    def retrieve(self, query: str, n_results: int = 5) -> str:
        if self.collection is None:
            return "RAG unavailable."
        try:
            total = self.collection.count()
            if total == 0:
                return "No data in knowledge base."
            results = self.collection.query(
                query_texts=[query],
                n_results=min(n_results, total)
            )
            return "\n".join(results["documents"][0])
        except Exception as e:
            return f"RAG error: {str(e)}"

    def retrieve_by_desk(self, query: str, desk: str, n_results: int = 4) -> str:
        if self.collection is None:
            return "RAG unavailable."
        try:
            total = self.collection.count()
            if total == 0:
                return "No data."
            results = self.collection.query(
                query_texts=[query],
                n_results=min(n_results, total),
                where={"desk": desk}
            )
            return "\n".join(results["documents"][0])
        except Exception as e:
            return f"RAG error: {str(e)}"

    def force_reingest(self):
        """Force fresh ingest — deletes old data and reloads everything"""
        try:
            existing = self.collection.get()["ids"]
            if existing:
                self.collection.delete(ids=existing)
        except: pass
        self.ingest_all()
        print("RAG: Force reingest complete ✅")
# PHASE1_ARCHITECTURE_VERIFICATION.md

Re-verification of the current codebase before any Phase 1 changes. Findings below were
first established via a full multi-agent, file-by-file audit conducted earlier in this
same session, then spot-checked again directly against the current source (grep/read)
immediately before writing this document. No code changed between the two passes
(`git status` shows the same untracked, unmodified tree; no commits exist yet on `main`).

Format per item: FILE PATH / STATUS / USED BY LIVE APPLICATION (YES/NO/UNKNOWN).
"Live application" = reachable from `web/` → `server/` (Express, :4000) → `fastapi_service/`
(FastAPI, :8000, internal-only) — the three processes actually served to a browser.

---

## 1. Actual frontend entry points

FILE PATH: `web/src/main.tsx`
STATUS: Working. Mounts `App.tsx` into the DOM.
USED BY LIVE APPLICATION: YES

FILE PATH: `web/src/App.tsx`
STATUS: Working. Defines the full route table (27 pages + `/login`), session bootstrap
(`POST /api/auth/refresh` on load), `ProtectedRoute`/`RoleRoute` guards.
USED BY LIVE APPLICATION: YES

FILE PATH: `web/vite.config.ts`
STATUS: Working. Dev server on port 5173, proxies `/api` → `http://localhost:4000`.
USED BY LIVE APPLICATION: YES

## 2. Actual Express server entry point

FILE PATH: `server/src/index.ts`
STATUS: Working (confirmed live and responding on :4000 during this session).
Middleware chain: helmet → cors → json → cookieParser → rate limiters → 28 routers
mounted under `/api/*` → errorHandler → `app.listen()` → `startScheduler()`.
USED BY LIVE APPLICATION: YES

## 3. Actual FastAPI entry point

FILE PATH: `fastapi_service/main.py`
STATUS: Working (confirmed live and responding on :8000 during this session).
Shared-secret middleware (`x-internal-secret`) gates every route except `/health` and
the Gmail OAuth paths. 28 routers mounted (`health` unprefixed, 27 with prefixes).
USED BY LIVE APPLICATION: YES

FILE PATH: `fastapi_service/core/config.py`
STATUS: Working. Every router does `from core import config` purely to trigger this
file's `sys.path.insert` side effect so root-level modules become importable.
USED BY LIVE APPLICATION: YES (silently, via import side effect — high blast radius if changed)

## 4. Existing orchestrators

FILE PATH: `agents/orchestrator.py`
STATUS: Working. Defines `MasterOrchestrator` (dispatches to 5 rule-based sub-agents:
`SalesAgent`, `AccountsAgent`, `TenderAgent`, `StockAgent`, `DollarAgent`, then makes one
Claude call for a narrative summary) plus `get_orchestrator()` (singleton) and
`get_dollar_trend()`. Confirmed present at lines 43 (`get_dollar_trend`), 74–403
(sub-agent classes), 403 (`MasterOrchestrator`), 659 (`get_orchestrator`).
USED BY LIVE APPLICATION: YES — `fastapi_service/routers/command_center.py` imports
`agents.orchestrator.get_orchestrator` and `get_dollar_trend`.

FILE PATH: `orchestrator.py` (repo root)
STATUS: Broken / dead. Defines `OrchestratorAgent` (line 8) — a keyword-based intent
router, unrelated in shape to `agents/orchestrator.py`. `api/main.py` imports
`from agents.orchestrator import OrchestratorAgent`, a name that does not exist in
`agents/orchestrator.py` (only `MasterOrchestrator` does) — this import fails.
`login_dashboard.py` separately tries `from orchestrator import get_orchestrator` /
`get_dollar_trend` from this root file, neither of which exists here either — caught by
a try/except that surfaces an on-screen warning in that legacy app.
USED BY LIVE APPLICATION: NO

## 5. Existing AI agents

FILE PATH: `agents/accounts_agent.py`
STATUS: Working.
USED BY LIVE APPLICATION: YES — `_load_billing()` is re-exported via
`fastapi_service/services/data_helpers.py::load_billing_df()`, used by `search.py`,
`predictions.py`, `alerts.py`, `client.py`, `overview.py`, `data_entry.py`.

FILE PATH: `agents/gmail_agent.py`
STATUS: Working.
USED BY LIVE APPLICATION: YES — `fastapi_service/routers/gmail.py` calls
`GmailAccount.get_emails/search_emails/categorize_email/generate_reply/send_reply`.

FILE PATH: `agents/sales_agent.py`
STATUS: Not verified reachable from live data; expects Excel columns (`status`,
`order_value`, `transit_status`, `stock_status`, `order_complete`) that do not appear
anywhere else in the codebase's data-loading code for the same file
(`utils/sales_loader.py` uses `client_name`/`gross_total`/`product`/`date` instead).
Likely errors if invoked against real `sales_data.xlsx`.
USED BY LIVE APPLICATION: NO (only reachable via dead root `orchestrator.py`/`api/main.py`)

FILE PATH: `agents/tender_agent.py`
STATUS: Same class of issue as `sales_agent.py` — expects columns
(`po_received`, `actual_cost`, `estimated_cost`, `submitted_on_time`) not used by
`utils/tender_loader.py` (`po_status`, `tender_value`, `client_name`).
USED BY LIVE APPLICATION: NO

FILE PATH: `agents/financial_agent.py`
STATUS: Working, but Streamlit-only entrypoint (`login_dashboard.py:6302`).
USED BY LIVE APPLICATION: NO

FILE PATH: `agents/prediction_agent.py`
STATUS: Working code, but explicitly bypassed. `fastapi_service/routers/predictions.py`
contains a code comment stating this file's `_load_all_data()` imports the entire
`login_dashboard.py` module (slow, returns 0 rows outside a real Streamlit run), so the
router reimplements the same three prompts (tender-win/cash-flow/pricing) inline instead.
USED BY LIVE APPLICATION: NO (logic duplicated, not reused)

FILE PATH: `agents/data_analysis_agent.py`
STATUS: Broken. Line 8: `from rag.rag_manager import get_rag_manager` — but
`rag/rag_manager.py` defines only a `RAGManager` class, no `get_rag_manager` function.
Hard `ImportError` at import time.
USED BY LIVE APPLICATION: NO

FILE PATH: `data_analysis_agent.py` (repo root)
STATUS: Working (imports `from rag_manager import get_rag_manager` — the root
`rag_manager.py`, which does define that function — so this copy does not share the
`agents/` copy's import bug).
USED BY LIVE APPLICATION: NO — only reachable from dead root `orchestrator.py`/`api/main.py`.

## 6. Existing Tally agent

FILE PATH: `tally_agent.py` (repo root)
STATUS: Working. Genuine Claude tool-use loop (up to 5 iterations) over `tally_mcp.py`'s
`TOOLS`. Confirmed live at `fastapi_service/routers/tally.py:209-212`
(`from tally_mcp import is_connected`; `if is_connected(): from tally_agent import
ask_tally_agent_simple`).
USED BY LIVE APPLICATION: YES

FILE PATH: `tally_mcp.py` (repo root)
STATUS: Working, but with unconfirmed live connectivity — `data/tally_config.json`
(the host/port config both this file and `utils/tally_connector.py` expect) does not
exist on disk; both fall back to hardcoded `localhost:9000` defaults.
USED BY LIVE APPLICATION: YES (as a dependency of `tally_agent.py` and `tally.py::/ask`),
but whether a live Tally instance actually answers on that port is UNKNOWN.

FILE PATH: `tally_master.py` (repo root)
STATUS: Working. Excel-export-based analytics + 300s in-process cache + `ask_tally_ai`
fallback (used when `tally_mcp.is_connected()` is false).
USED BY LIVE APPLICATION: YES — `fastapi_service/routers/tally.py`.

## 7. Existing automation scheduler

FILE PATH: `server/src/services/scheduler.ts`
STATUS: Working — confirmed via source (`cron.schedule` calls at lines 102–104 for
`dailyAlertCheck` (9am), `eveningSummary` (6pm), `autoStockReport` (Mon 8am)) and started
at Express boot via `startScheduler()` in `server/src/index.ts`.
USED BY LIVE APPLICATION: YES

FILE PATH: `run_daily_alerts.py` / `.bat`, `run_evening_summary.py`, `run_pdf_report.py`
STATUS: Legacy. Superseded by `scheduler.ts` per that file's own code comment
("Replaces the old Windows Task Scheduler + .bat file approach").
USED BY LIVE APPLICATION: NO

FILE PATH: `live_sync.py`'s `schedule`-package background thread
STATUS: Legacy/orphaned relative to the live stack. Only started from a button handler
inside `login_dashboard.py` (`start_scheduler()`); no caller in `fastapi_service`/`server`.
USED BY LIVE APPLICATION: NO (the module's `run_sync()` function IS reachable live via
`POST /api/live-sync/sync`, but only on-demand — it is never scheduled by the live app)

## 8. Existing alert systems

FILE PATH: `fastapi_service/routers/alerts.py` (`_compute_alerts`)
STATUS: Working.
USED BY LIVE APPLICATION: YES — this is what `scheduler.ts`'s `dailyAlertCheck` job
actually queries via `GET /alerts`.

FILE PATH: `alerts/alert_agent.py`
STATUS: Working code, but orphaned — no scheduler/task registration references it anywhere.
USED BY LIVE APPLICATION: NO

FILE PATH: `run_daily_alerts.py`
STATUS: Legacy, see §7.
USED BY LIVE APPLICATION: NO

## 9. Existing RAG systems

FILE PATH: `rag/rag_manager.py`, `rag/ingestor.py`, `rag/retriever.py`
STATUS: Working code (ChromaDB store at `rag/chromadb/` confirmed present on disk with
real data — collection `permaweld_knowledge`), but `grep -r "rag_manager|retriever|
ingestor" fastapi_service/ server/src` returns zero matches.
USED BY LIVE APPLICATION: NO

FILE PATH: `rag_manager.py` (repo root)
STATUS: Working code (ChromaDB store at `rag/chroma/` confirmed present on disk —
collection `permaweld_data`, confirmed via direct grep in this session:
`CHROMA_PATH = r"...\rag\chroma"`, `COLLECTION_NAME = "permaweld_data"`).
USED BY LIVE APPLICATION: NO

## 10. Existing ChromaDB databases

FILE PATH: `rag/chromadb/` (on-disk store, `chroma.sqlite3` + HNSW index dir)
STATUS: Exists, has real embedded data. Collection: `permaweld_knowledge`.
USED BY LIVE APPLICATION: NO

FILE PATH: `rag/chroma/` (on-disk store, separate `chroma.sqlite3` + HNSW index dir)
STATUS: Exists, has real embedded data. Collection: `permaweld_data`.
USED BY LIVE APPLICATION: NO

FILE PATH: `rag/chroma_db/` (referenced by `rag/ingestor.py`/`rag/retriever.py`)
STATUS: Does not exist on disk — this ingestor/retriever pair has apparently never been
run in this environment (its code also contains a foreign hardcoded path,
`D:\permaweld_packages`).
USED BY LIVE APPLICATION: NO

## 11. Existing data sources

FILE PATH: `data/desk1_sales/sales_data.xlsx`, `data/desk2_tender/tender_data.xlsx`,
`data/desk3_accounts/{accounts,billing,outstanding}_data*.xlsx`, `data/stock/stock_data.xlsx`
STATUS: Present, actively read via `utils/*_loader.py`. This is the real operational
"database" for the live app.
USED BY LIVE APPLICATION: YES

FILE PATH: `data/tally_exports/tally_sales.xlsx`
STATUS: Present. `tally_purchases.xlsx`, `tally_stock.xlsx`, `tally_outstanding.xlsx`
(all expected by `tally_master.py`) are NOT present — those analytics return empty.
USED BY LIVE APPLICATION: YES (partially — only the sales export has real data)

FILE PATH: `data/permaweld.db` (SQLite)
STATUS: Present, built by `database_builder.py` from `data/tally_exports/*.xlsx`.
USED BY LIVE APPLICATION: NO direct FastAPI router touches it — only `live_sync.py`
reads/writes it, and `live_sync.py` is only live-reachable via the on-demand
`POST /api/live-sync/sync` endpoint (not scheduled automatically).

FILE PATH: `permaweld.db` (SQLite, repo root)
STATUS: Present, but confirmed orphaned — no file other than `database.py` itself
imports it.
USED BY LIVE APPLICATION: NO

FILE PATH: various `data/*.json` (users.json, login_history.json, quote_log.json,
quote_counter.json, awarded.json, tenders.json, cross_desk_notifications.json,
od_settings.json, dispatch_log.json, stock_transactions.json, sync_status.json,
stock_mapping.json, tender_mapping.json, sales_invoices.json)
STATUS: Present, each read/written by specific modules (see prior full audit for the
per-file mapping).
USED BY LIVE APPLICATION: YES for most (quote_log/quote_counter/awarded/tenders/
cross_desk_notifications/od_settings/dispatch_log — confirmed touched by live FastAPI
routers); UNKNOWN for `stock_mapping.json` specifically (content pattern matches the
`col_map`/`header_row` caching convention used elsewhere, but no literal filename match
was found via grep in the prior audit — flagged there as unconfirmed, not re-resolved here).

## 12. Existing Command Center

FILE PATH: `fastapi_service/routers/command_center.py`
STATUS: Working. Four endpoints (`/daily-briefing`, `/last-report`, `/dollar`, `/query`),
all backed by `agents/orchestrator.py`.
USED BY LIVE APPLICATION: YES

FILE PATH: `web/src/pages/CommandCenter.tsx`
STATUS: Working (confirmed by full file read earlier in this session) — two-tab UI
(Daily Briefing, Dollar Intelligence).
USED BY LIVE APPLICATION: YES

---

## Summary table

| Area | Live implementation | Dead/legacy implementation(s) |
|---|---|---|
| Orchestrator | `agents/orchestrator.py::MasterOrchestrator` | root `orchestrator.py::OrchestratorAgent` |
| RAG / ChromaDB | none — fully disconnected | `rag/rag_manager.py` (+`rag/chromadb`), root `rag_manager.py` (+`rag/chroma`), `rag/ingestor.py`+`rag/retriever.py` (+missing `rag/chroma_db`) |
| Tally | `tally_agent.py` + `tally_mcp.py` + `tally_master.py` | none — this is the one area with no dead duplicate, only unconfirmed live-config |
| Scheduler | `server/src/services/scheduler.ts` | `run_daily_alerts.py`/`.bat`, `run_evening_summary.py`, `run_pdf_report.py`, `live_sync.py`'s `schedule`-thread |
| Alerts | `fastapi_service/routers/alerts.py` | `alerts/alert_agent.py`, `run_daily_alerts.py`, `live_sync.py::generate_live_alerts` |
| Command Center | `fastapi_service/routers/command_center.py` + `agents/orchestrator.py` | none |
| Prediction agents | inline logic in `fastapi_service/routers/predictions.py` | `agents/prediction_agent.py` (duplicated, not reused) |
| Sales/Tender rule agents | none live | `agents/sales_agent.py`, `agents/tender_agent.py` (schema-mismatched, unreachable) |

No modifications were made to any file while producing this document.

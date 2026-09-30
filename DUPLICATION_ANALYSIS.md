# DUPLICATION_ANALYSIS.md

Duplicate or overlapping implementations found in the current codebase. Nothing listed
here has been deleted or modified — this is analysis only, per Phase 1 rules.

---

## SYSTEM: Orchestrator

IMPLEMENTATION A:
File: `agents/orchestrator.py` (`MasterOrchestrator`, `get_orchestrator()`, `get_dollar_trend()`)

IMPLEMENTATION B:
File: `orchestrator.py` (repo root) (`OrchestratorAgent`)

LIVE IMPLEMENTATION: A (`agents/orchestrator.py`) — imported by
`fastapi_service/routers/command_center.py`.

STATUS: A = Working. B = Broken (its only caller, `api/main.py`, imports a class name
`OrchestratorAgent` from the wrong module path and fails; `login_dashboard.py` also
references two functions that don't exist in this file, caught by try/except).

RECOMMENDATION: Keep A as-is (it's live and working). Investigate B before touching it —
it is dead code, not accidentally-shadowed live code, so there is no urgency, but it
should not be assumed safe to reuse or delete without first fixing `api/main.py`'s import
or deciding to retire the CLI path entirely. Do not delete in Phase 1.

---

## SYSTEM: RAG / vector retrieval

IMPLEMENTATION A:
File: `rag/rag_manager.py` (+ `rag/ingestor.py`, `rag/retriever.py`)
Store: `rag/chromadb/` — collection `permaweld_knowledge`

IMPLEMENTATION B:
File: `rag_manager.py` (repo root)
Store: `rag/chroma/` — collection `permaweld_data`

LIVE IMPLEMENTATION: Neither. `grep -r "rag_manager|retriever|ingestor"` across
`fastapi_service/` and `server/src/` returns zero matches in both directions.

STATUS: Both Working (as code — both ChromaDB stores exist on disk with real embedded
data), but both Legacy in the sense that nothing in the live app calls either one. A
third variant referenced by `rag/ingestor.py`/`rag/retriever.py` targets `rag/chroma_db/`,
which does not exist on disk at all — that pairing has effectively never run successfully
in this environment.

ADDITIONAL FINDING: `agents/prediction_agent.py` imports the unqualified `rag_manager`
(resolves to Implementation B, the root file, via `sys.path`) while every other RAG
consumer (`agents/sales_agent.py`, `agents/tender_agent.py`, `agents/data_analysis_agent.py`,
`orchestrator.py` root) uses `rag.rag_manager` (Implementation A) — meaning even the
non-live consumers of RAG disagree on which vector store to query.

RECOMMENDATION: Investigate before adapting anything to the future Agent Core. Since
neither is live, there is no compatibility risk in leaving both untouched during Phase 1.
When a future phase decides to wire RAG into the live app, pick ONE implementation
(A is the more actively-maintained-looking one, using `config/settings.py` centrally
rather than a hardcoded path) and treat the other as deprecated, rather than merging them.

---

## SYSTEM: Data-analysis / cross-desk summarization agent

IMPLEMENTATION A:
File: `data_analysis_agent.py` (repo root) — imports `from rag_manager import get_rag_manager`
(root `rag_manager.py`, which does export that function)

IMPLEMENTATION B:
File: `agents/data_analysis_agent.py` — imports `from rag.rag_manager import get_rag_manager`
(`rag/rag_manager.py`, which does NOT export that function)

LIVE IMPLEMENTATION: Neither.

STATUS: A = Working (imports resolve). B = Broken (`ImportError` at import time).

RECOMMENDATION: Investigate. If this capability is wanted in a future agent, A is the
non-broken starting point, but both are unreachable from the live app today and neither
should be adapted into the Agent Core until the RAG duplication above is resolved (this
agent depends on it).

---

## SYSTEM: Alert computation

IMPLEMENTATION A:
File: `fastapi_service/routers/alerts.py` (`_compute_alerts`)

IMPLEMENTATION B:
File: `alerts/alert_agent.py` (`AlertAgent.run_all_checks`)

IMPLEMENTATION C:
File: `run_daily_alerts.py` (root, standalone script)

IMPLEMENTATION D:
File: `live_sync.py` (`generate_live_alerts`, queries `data/permaweld.db` directly)

LIVE IMPLEMENTATION: A — this is what `server/src/services/scheduler.ts`'s
`dailyAlertCheck` cron job actually calls via `GET /api/alerts` → `GET /alerts`.

STATUS: A = Working, live. B = Working code, orphaned (no scheduler/task references it).
C = Legacy, superseded per `scheduler.ts`'s own code comment. D = Working code, orphaned
relative to the live stack (only runs if the legacy Streamlit dashboard's "Auto Sync ON"
button is clicked).

RECOMMENDATION: Keep A untouched (it's live). Deprecate Later for B, C, D — they compute
alerts using different thresholds/logic and different data sources (B and C both use
`agents.accounts_agent`/`utils.*_loader`, but with different fallback orders; D queries
SQLite directly with its own thresholds). A future consolidation should treat A as the
one source of truth and retire the others, but that is out of scope for Phase 1.

---

## SYSTEM: Tally integration

IMPLEMENTATION A (batch/Excel path):
File: `tally_master.py` (root) + `utils/tally_loader.py` + `utils/tally_purchase_loader.py`

IMPLEMENTATION B (live/XML-over-HTTP path):
File: `tally_mcp.py` (root, dict-returning, feeds the Claude tool-use agent) +
`utils/tally_connector.py` (DataFrame-returning, near-duplicate XML-fetch logic)

LIVE IMPLEMENTATION: Both A and B are live simultaneously, via two separate API surfaces —
`fastapi_service/routers/tally.py` (wraps A, plus falls back to B's `tally_agent.py` for
`/ask` when `tally_mcp.is_connected()`) and `fastapi_service/routers/tally_connect.py`
(wraps B exclusively).

STATUS: A = Partial (3 of 4 expected Excel export files missing on disk). B = Unconfirmed
(`data/tally_config.json` does not exist; both `tally_mcp.py` and `utils/tally_connector.py`
fall back to hardcoded `localhost:9000` — whether a live Tally instance actually answers
there could not be verified by static inspection).

ADDITIONAL FINDING: `tally_master.py`'s own loaders and `utils/tally_loader.py` use
**different column names** for the same concepts (`party`/`amount` vs
`client_name`/`gross_total`) — flagged in a `fastapi_service/routers/tally.py` code
comment as a known "don't mix the two" gotcha.

RECOMMENDATION: Keep both — this is not a dead-vs-live duplication like the others, both
paths are genuinely in active use for different purposes (offline analytics vs live
queries). Do not rewrite per the strict rules. The one actionable item (documented, not
fixed, in Phase 1): reconcile the column-naming mismatch between `tally_master.py`'s
loaders and `utils/tally_loader.py` before any future agent is built on top of either.

---

## SYSTEM: Scheduler

IMPLEMENTATION A:
File: `server/src/services/scheduler.ts` (node-cron, in-process)

IMPLEMENTATION B:
File: `run_daily_alerts.py`/`.bat`, `run_evening_summary.py`, `run_pdf_report.py`
(Windows Task Scheduler)

IMPLEMENTATION C:
File: `live_sync.py`'s `schedule`-package thread (Streamlit-only)

IMPLEMENTATION D:
File: `setup_backup_scheduler.bat` (Windows Task Scheduler, backup job — never migrated to A)

LIVE IMPLEMENTATION: A.

STATUS: A = Working, live, confirmed via `cron.schedule` calls in source. B = Legacy,
explicitly superseded per A's own code comment. C = Orphaned (Streamlit-only trigger).
D = Working but never consolidated into A — a genuine gap, since backup is the one
scheduled job NOT covered by the live scheduler.

RECOMMENDATION: Keep A untouched. Deprecate Later for B and C. Investigate D — whether
backup scheduling should be migrated into `scheduler.ts` is a reasonable Phase 2+
question, but out of scope now.

---

## SYSTEM: Data loaders (Sales/Tender column-naming)

IMPLEMENTATION A:
File: `utils/sales_loader.py`, `utils/tender_loader.py` (used throughout `fastapi_service`)

IMPLEMENTATION B:
File: `agents/sales_agent.py`, `agents/tender_agent.py` (own inline `pd.read_excel` with
different expected column names)

LIVE IMPLEMENTATION: A.

STATUS: A = Working, live. B = Likely broken against the real files (schema mismatch —
see `DATA_SCHEMA_AUDIT.md` for full detail).

RECOMMENDATION: Investigate before ever adapting B into the Agent Core. B should not be
wrapped in an adapter until its expected schema is reconciled with A's.

---

## Summary

| System | Live impl. | Dead/duplicate impl(s). | Recommendation |
|---|---|---|---|
| Orchestrator | `agents/orchestrator.py` | root `orchestrator.py` | Keep live one; investigate dead one |
| RAG/ChromaDB | none | `rag/rag_manager.py`, root `rag_manager.py`, `rag/ingestor.py`+`retriever.py` | Investigate; pick one before Phase 2 wiring |
| Data-analysis agent | none | root `data_analysis_agent.py`, `agents/data_analysis_agent.py` | Investigate; blocked on RAG decision |
| Alerts | `fastapi_service/routers/alerts.py` | `alerts/alert_agent.py`, `run_daily_alerts.py`, `live_sync.py` | Keep live one; deprecate later |
| Tally | both `tally_master.py` (batch) and `tally_mcp.py`/`tally_connector.py` (live) | none dead — both genuinely used | Keep both; document schema mismatch |
| Scheduler | `scheduler.ts` | `run_daily_alerts.py` family, `live_sync.py` thread, `setup_backup_scheduler.bat` | Keep live one; investigate backup gap |
| Sales/Tender agents | `utils/*_loader.py` | `agents/sales_agent.py`, `agents/tender_agent.py` | Investigate schema before any adapter |

Nothing was deleted, deprecated, or modified while producing this document.

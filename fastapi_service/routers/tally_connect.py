import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai

router = APIRouter()


def _records(df: pd.DataFrame, limit: int = 500) -> list:
    if df is None or df.empty:
        return []
    return df.fillna("").head(limit).to_dict(orient="records")


@router.get("/status")
def status():
    from utils.tally_connector import get_current_config, is_tally_running

    cfg = get_current_config()
    running = is_tally_running(cfg.get("host"), cfg.get("port"))
    company = None
    if running:
        try:
            from utils.tally_connector import get_company_name
            company = get_company_name()
        except Exception:
            company = None
    return {"connected": running, "config": cfg, "company_name": company}


class ConfigRequest(BaseModel):
    host: str = "localhost"
    port: int = 9000


@router.post("/config")
def set_config(body: ConfigRequest):
    from utils.tally_connector import save_config
    save_config(body.host, body.port)
    return {"status": "ok"}


@router.get("/fetch/sales")
def fetch_sales(from_date: str = "20220401", to_date: str | None = None):
    from utils.tally_connector import fetch_sales_live
    return {"rows": _records(fetch_sales_live(from_date, to_date))}


@router.get("/fetch/purchases")
def fetch_purchases(from_date: str = "20220401", to_date: str | None = None):
    from utils.tally_connector import fetch_purchases_live
    return {"rows": _records(fetch_purchases_live(from_date, to_date))}


@router.get("/fetch/stock")
def fetch_stock(as_on_date: str | None = None):
    from utils.tally_connector import fetch_stock_live
    return {"rows": _records(fetch_stock_live(as_on_date))}


@router.get("/fetch/outstanding")
def fetch_outstanding(as_on_date: str | None = None):
    from utils.tally_connector import fetch_outstanding_live
    return {"rows": _records(fetch_outstanding_live(as_on_date))}


@router.post("/sync-all")
def sync_all(from_date: str = "20220401"):
    from utils.tally_connector import sync_all_from_tally
    return sync_all_from_tally(from_date)


class IngestHistoricalRequest(BaseModel):
    # MASTER TASK v3, Part 2 — defaults changed from "20220401"/explicit-
    # full-history to None/incremental. See agent_core.tally_history.
    # ingestion.run_ingestion()'s own docstring for the full reasoning
    # (the hardcoded full-history default was the real cause of a
    # reliability bug: an unbounded multi-year, multi-entity fetch on
    # every single scheduled call, routinely exceeding the Express HTTP
    # client's own 60s timeout). An explicit from_date here still works
    # exactly as before for a caller that wants one.
    from_date: str | None = None
    to_date: str | None = None
    force_full: bool = False


@router.post("/ingest-historical")
def ingest_historical(body: IngestHistoricalRequest):
    """Phase 27 — Automated Append-Only Tally Ingestion. Fetches real data
    from the live connector (same source as /sync-all) and appends only
    genuinely new records to the isolated historical store; never touches
    /sync-all's own existing behavior or any authoritative business file.
    Returns statistics only — never the raw ingested payload.

    MASTER TASK v3, Part 2 — now calls run_scheduled_ingestion(), which
    combines this (summary-level) ingestion with the line-item detail
    ingestion (including `sales_detail` for the first time on an ongoing
    automated basis — see voucher_detail_ingestion.py's own docstring)
    that nothing previously called at all. This is the one endpoint the
    daily scheduler (server/src/services/tallyIngestionScheduler.ts)
    hits, so wiring detail ingestion in here is what actually makes it
    run on a schedule rather than needing a second, separate cron entry.

    2026-12-13 — this route now takes the SAME shared cross-process sync
    lock as the background routes below, via run_under_sync_lock(). It
    previously took no lock at all, so it could overlap a scheduled or
    background sync, or another copy of itself, against Tally's single
    HTTP worker and the same historical store. That happened for real on
    2026-12-13: a 10-minute client timeout on this route prompted a
    re-run while the first was still working server-side (an HTTP
    client's timeout abandons the wait, it does not cancel the work).
    A refused run returns `already_running` with the job actually
    holding the lock — the same honest shape the background routes
    return — rather than queueing or silently proceeding."""
    from agent_core.tally_history.sync_run_status import JOB_TALLY_INGESTION, run_under_sync_lock
    from agent_core.tally_history.voucher_detail_ingestion import run_scheduled_ingestion

    def _work() -> dict:
        if body.from_date is not None:
            # An explicit from_date is a deliberate, specific-window request
            # (e.g. a manual admin resync) — honor it exactly, bypassing the
            # cursor for both legs, same as run_ingestion()'s own contract.
            from agent_core.tally_history.ingestion import run_ingestion
            from agent_core.tally_history.voucher_detail_ingestion import run_detail_ingestion

            summary_result = run_ingestion(body.from_date, body.to_date)
            detail_result = run_detail_ingestion(body.from_date, body.to_date)
            combined_errors = list(summary_result.get("errors", [])) + list(detail_result.get("errors", []))
            # MASTER TASK v3 — company-targeting fix. Same priority as
            # run_scheduled_ingestion()'s own status combination: a company
            # mismatch must never be masked as a generic PARTIAL_ERROR.
            statuses = {summary_result["status"], detail_result["status"]}
            if "COMPANY_MISMATCH" in statuses:
                combined_status = "COMPANY_MISMATCH"
            elif combined_errors:
                combined_status = "PARTIAL_ERROR"
            else:
                combined_status = "OK"
            return {
                "status": combined_status,
                "started_at": summary_result["started_at"],
                "completed_at": detail_result["completed_at"],
                "records_fetched": summary_result["records_fetched"] + detail_result["records_fetched"],
                "records_added": summary_result["records_added"] + detail_result["records_added"],
                "duplicates_skipped": summary_result["duplicates_skipped"] + detail_result["duplicates_skipped"],
                "errors": combined_errors,
                "configured_company": summary_result.get("configured_company") or detail_result.get("configured_company"),
                "actual_company": summary_result.get("actual_company") or detail_result.get("actual_company"),
                "summary": summary_result,
                "detail": detail_result,
            }

        return run_scheduled_ingestion(force_full=body.force_full)

    ran, result = run_under_sync_lock(JOB_TALLY_INGESTION, _work)
    if not ran:
        return _already_running_response(JOB_TALLY_INGESTION)
    return result


# ════════════════════════════════════════════════════════════
# Background sync — owner request, 2026-11-25. A full scheduled
# ingestion pass (run_scheduled_ingestion(), above) now routinely takes
# 4-8+ minutes; the Node scheduler used to call /ingest-historical
# synchronously with a 180s client timeout, which never stopped the
# real Python-side work (axios's timeout only abandons the client-side
# wait) — so a timed-out tick left real ingestion running in a FastAPI
# worker thread while the NEXT tick could start ANOTHER overlapping run
# against the same Tally connection and the same historical store.
# Confirmed live in logs/express_task.log's own repeating "today's
# 5:30am slot already passed" + "timeout of 180000ms exceeded" pattern.
#
# These three routes are the new, additive background-job surface the
# Node scheduler now uses instead: POST .../background starts the job
# and returns immediately (started | already_running), GET
# /sync-status reports each job type's current/last-known state. The
# pre-existing synchronous /ingest-historical above is UNCHANGED — any
# existing caller (e.g. a manual admin resync with an explicit
# from_date) keeps working exactly as before.
# ════════════════════════════════════════════════════════════


@router.post("/ingest-historical/background")
def ingest_historical_background():
    from agent_core.tally_history.sync_run_status import JOB_TALLY_INGESTION, try_start_run
    from agent_core.tally_history.voucher_detail_ingestion import run_scheduled_ingestion

    started = try_start_run(JOB_TALLY_INGESTION, lambda: run_scheduled_ingestion(force_full=False))
    return _background_start_response(JOB_TALLY_INGESTION, started)


@router.post("/stock-master-sync/background")
def stock_master_sync_background():
    from agent_core.tally_history.master_sync import run_stock_and_outstanding_sync
    from agent_core.tally_history.sync_run_status import JOB_STOCK_MASTER_SYNC, try_start_run

    # override_existing=True — this sync's whole point is refreshing an
    # otherwise-stale snapshot with the live company's current data, the
    # same choice the manual run made during the 2026-11-25 investigation.
    started = try_start_run(JOB_STOCK_MASTER_SYNC, lambda: run_stock_and_outstanding_sync(override_existing=True))
    return _background_start_response(JOB_STOCK_MASTER_SYNC, started)


@router.post("/master-data-sync/background")
def master_data_sync_background():
    """Added 2026-12-04 (TASK BATCH item 1 follow-up) — run_master_sync()
    (ledgers/groups/voucher types/stock item masters/etc., including the
    ledger_master entity type the non-customer-ledger exclusion rule
    depends on) was never called by any scheduler — only run_stock_and_
    outstanding_sync() above was, and that function never writes to
    ledger_master at all, which is why it sat stale since 2026-10-15
    with nothing ever refreshing it. Same shared-lock background-job
    pattern as the two routes above."""
    from agent_core.tally_history.master_sync import run_master_sync
    from agent_core.tally_history.sync_run_status import JOB_MASTER_DATA_SYNC, try_start_run

    # override_existing=True — same reasoning as stock_master_sync_background
    # above: this sync's whole point is refreshing an otherwise-stale
    # snapshot with the live company's current data.
    started = try_start_run(JOB_MASTER_DATA_SYNC, lambda: run_master_sync(override_existing=True))
    return _background_start_response(JOB_MASTER_DATA_SYNC, started)


def _background_start_response(job_type: str, started: bool) -> dict:
    if started:
        return {"status": "started"}
    return _already_running_response(job_type)


def _already_running_response(job_type: str) -> dict:
    """The honest "someone else holds the lock" reply, shared by the
    background routes and the synchronous /ingest-historical route.

    Real bug found live, 2026-11-25: the job that's ACTUALLY running may
    be a DIFFERENT job_type than the one this request tried to start
    (that's the whole point of the shared lock — e.g. a stock-master-sync
    request refused while a Tally ingestion holds it). Reporting
    `job_type`'s own (empty) status would show started_at=null and give
    no clue which real job is in progress."""
    from agent_core.tally_history.sync_run_status import STATUS_RUNNING, get_sync_run_status_store

    all_statuses = get_sync_run_status_store().get_all()
    running_entry = next((v for v in all_statuses.values() if v.get("status") == STATUS_RUNNING), None)
    if running_entry is not None:
        running_job_type = next(k for k, v in all_statuses.items() if v is running_entry)
        return {"status": "already_running", "running_job_type": running_job_type, "started_at": running_entry.get("started_at")}
    # The lock was held by something that finished between the acquire
    # failing and this lookup (an extremely tight real race) — honest
    # "already_running, details unknown" rather than a fabricated guess.
    return {"status": "already_running", "running_job_type": None, "started_at": None}


@router.get("/sync-status")
def sync_status():
    from agent_core.tally_history.sync_run_status import get_sync_run_status_store

    return get_sync_run_status_store().get_all()


# ════════════════════════════════════════════════════════════
# TALLY AI AGENT / TALLY INTELLIGENCE
# Role enforcement happens at the Express layer (server/src/routes/
# tallyConnect.routes.ts), PLUS agent_core.tally_intelligence.agent
# enforces md-only again internally — the same defense-in-depth pattern
# agent_core.pattern_intelligence.service / agent_core.customer_identity.
# population already use.
# ════════════════════════════════════════════════════════════


@router.get("/data-quality")
def data_quality():
    """Per-category AVAILABLE/LIMITED/NOT_AVAILABLE status for the real
    Tally historical store — never treats missing data as zero."""
    from agent_core.tally_history.data_quality import assess_tally_data_quality

    return assess_tally_data_quality()


@router.get("/business-summary")
def business_summary():
    """Real record counts + last-sync metadata from the real Tally
    historical store."""
    from agent_core.tally_intelligence.analytics import business_summary as _business_summary

    return _business_summary()


class TallyQueryRequest(BaseModel):
    role: str
    question: str
    canonical_customer_id: str | None = None


@router.post("/query")
def query(body: TallyQueryRequest):
    """Phase 7 — Tally AI Agent. A deterministic intent router over real,
    already-computed Tally-scoped data — never a free-form LLM call, never
    a fabricated number. See agent_core.tally_intelligence.agent."""
    from agent_core.tally_intelligence.agent import UnauthorizedTallyAgentError, answer_tally_question

    try:
        return answer_tally_question(body.question, role=body.role, canonical_customer_id=body.canonical_customer_id)
    except UnauthorizedTallyAgentError as e:
        raise HTTPException(status_code=403, detail=str(e))

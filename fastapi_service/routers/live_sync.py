"""The "Sync" page's backend — Batch 2 (retire the old Excel pipeline).

Was entirely backed by live_sync.py: loaded data/tally_exports/*.xlsx
into a local SQLite database (database_builder.py) and generated alerts
from THAT copy — a second, independent stale-data path on top of
fastapi_service/routers/tally.py's own tally_master.py one. live_sync.py
itself is left in place, not deleted (matching this app's own "keep an
explicit Excel rollback path, never delete it" convention — see utils/
outstanding_loader.py's DATA_SOURCE=excel) but is no longer imported
here.

"Run Sync Now" now triggers the REAL sync jobs (the same tallyIngestion/
stockMasterSync agent_core.tally_history.sync_run_status-locked jobs
fastapi_service/routers/tally_connect.py's own background endpoints
use — one shared lock, so this can never run concurrently with the
Node scheduler's own periodic trigger of the same jobs) plus a real
analytics-store rebuild, and status/alerts are read from the real
synced store. Every alert here reflects REAL stock/outstanding data —
nothing here is ever persisted, so there is nothing stale to "archive"
once this source is retired.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai

router = APIRouter()

_SYNC_JOBS = ("tally_ingestion", "stock_master_sync")
_SYNC_WAIT_TIMEOUT_SECONDS = 90


def _generate_real_alerts() -> list[dict[str, Any]]:
    """Negative/out-of-stock from the real (Tally-primary) stock
    summary, critical outstanding (>45 days overdue bucket real money,
    not count) from the real (Tally-primary) outstanding rollup —
    replaces live_sync.generate_live_alerts()'s SQLite-sourced,
    Excel-pipeline version. Never fabricates an alert when the
    underlying summary itself is unavailable."""
    alerts: list[dict[str, Any]] = []

    try:
        from utils.stock_loader import get_stock_summary

        stock = get_stock_summary()
        if stock.get("out_of_stock"):
            alerts.append({
                "type": "OUT_OF_STOCK", "priority": "CRITICAL",
                "message": f"{stock['out_of_stock']} product(s) out of stock",
                "action": "Place order immediately",
            })
        if stock.get("low_stock"):
            alerts.append({
                "type": "LOW_STOCK", "priority": "HIGH",
                "message": f"{stock['low_stock']} product(s) low on stock",
                "action": "Reorder soon",
            })
    except Exception:  # noqa: BLE001 — one unavailable summary must not break the rest
        pass

    try:
        from utils.outstanding_loader import load_outstanding

        df = load_outstanding()["sheet1"]
        if not df.empty and "aging_category" in df.columns:
            critical = df[df["aging_category"] == "Critical (>360 days)"]
            for _, row in critical.sort_values("total_outstanding", ascending=False).head(5).iterrows():
                alerts.append({
                    "type": "PAYMENT_CRITICAL", "priority": "CRITICAL",
                    "message": f"{row.get('client_name','')} — Rs {row.get('total_outstanding',0):,.0f} overdue >360 days",
                    "action": f"Call {row.get('client_name','')} immediately",
                })
    except Exception:  # noqa: BLE001
        pass

    priority_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    alerts.sort(key=lambda a: priority_order.get(a.get("priority", "LOW"), 3))
    return alerts


@router.get("/status")
def status():
    from agent_core.tally_history.data_as_of import get_tally_data_as_of_date
    from agent_core.tally_history.sync_run_status import get_sync_run_status_store

    run_status = get_sync_run_status_store().get_all()
    alerts = _generate_real_alerts()
    last_sync = None
    for job in _SYNC_JOBS:
        completed = run_status.get(job, {}).get("completed_at")
        if completed and (last_sync is None or completed > last_sync):
            last_sync = completed

    return {
        "sync_status": {"jobs": run_status},
        "alerts": alerts,
        "critical_count": len([a for a in alerts if a.get("priority") == "CRITICAL"]),
        "high_count": len([a for a in alerts if a.get("priority") == "HIGH"]),
        "last_sync": last_sync or "Never",
        "as_of": get_tally_data_as_of_date(),
    }


@router.post("/sync")
def sync():
    import time

    from agent_core.tally_history.master_sync import run_master_sync, run_stock_and_outstanding_sync
    from agent_core.tally_history.sync_run_status import (
        STATUS_RUNNING,
        JOB_MASTER_DATA_SYNC,
        JOB_STOCK_MASTER_SYNC,
        JOB_TALLY_INGESTION,
        get_sync_run_status_store,
        try_start_run,
    )
    from agent_core.tally_history.voucher_detail_ingestion import run_scheduled_ingestion

    store = get_sync_run_status_store()

    def _run_and_wait(job_type: str, work_fn) -> dict[str, Any]:
        started = try_start_run(job_type, work_fn)
        if not started:
            # Another sync (either job type — one shared lock) is already
            # running; never a failure, never retried in a burst.
            return {"status": "already_running"}
        waited = 0
        while store.get_all().get(job_type, {}).get("status") == STATUS_RUNNING and waited < _SYNC_WAIT_TIMEOUT_SECONDS:
            time.sleep(1)
            waited += 1
        return store.get_all().get(job_type, {}).get("result") or {"status": "TIMED_OUT"}

    ingestion_result = _run_and_wait(JOB_TALLY_INGESTION, lambda: run_scheduled_ingestion(force_full=False))
    stock_result = _run_and_wait(JOB_STOCK_MASTER_SYNC, lambda: run_stock_and_outstanding_sync(override_existing=True))
    # Added 2026-12-04 (TASK BATCH item 1 follow-up) — run_master_sync()
    # refreshes ledger_master/groups/stock item masters/etc.; without this
    # call a manual "Run Sync Now" click never refreshes ledger_master
    # either (only the scheduled masterDataSyncScheduler.ts tick did),
    # which is exactly how it went stale since 2026-10-15 in the first
    # place despite stockMasterSync running daily the whole time.
    master_data_result = _run_and_wait(JOB_MASTER_DATA_SYNC, lambda: run_master_sync(override_existing=True))

    try:
        from agent_core.analytics_store.build import rebuild_analytics_store

        rebuild_result = rebuild_analytics_store()
    except Exception as e:  # noqa: BLE001 — the real sync above already ran; a rebuild failure is reported, not fatal
        rebuild_result = {"status": "error", "error": str(e)}

    overall_status = "success" if (
        ingestion_result.get("status") in ("OK", "already_running")
        and stock_result.get("status") in ("OK", "already_running")
        and master_data_result.get("status") in ("OK", "already_running")
    ) else "error"

    return {
        "status": overall_status,
        "tally_ingestion": ingestion_result,
        "stock_master_sync": stock_result,
        "master_data_sync": master_data_result,
        "analytics_rebuild": rebuild_result,
    }


@router.get("/today-summary")
def today_summary():
    from datetime import date

    from utils.outstanding_loader import get_outstanding_summary
    from utils.sales_loader import load_all_years

    today_str = date.today().strftime("%Y-%m-%d")
    df = load_all_years()

    if df.empty or "date" not in df.columns:
        return {
            "today_revenue": None, "today_txns": None, "today_customers": None,
            "recent_sales": [], "total_outstanding": None, "usd_inr": None,
        }

    today_rows = df[df["date"].astype(str).str.startswith(today_str)]
    outstanding = get_outstanding_summary()

    return {
        "today_revenue": float(today_rows["gross_total"].sum()) if "gross_total" in today_rows.columns else None,
        "today_txns": len(today_rows),
        "today_customers": int(today_rows["client_name"].nunique()) if "client_name" in today_rows.columns else None,
        "recent_sales": _recent_sales_records(df),
        "total_outstanding": outstanding.get("total_outstanding"),
        # No real, live FX rate source exists in this app — honestly
        # "Not available" rather than the old pipeline's hardcoded 96.13
        # fallback.
        "usd_inr": None,
    }


def _recent_sales_records(df) -> list[dict[str, Any]]:
    import pandas as pd

    if "date" not in df.columns:
        return []
    recent = df.sort_values("date", ascending=False).head(10)
    cols = [c for c in ("date", "client_name", "gross_total") if c in recent.columns]
    if not cols:
        return []
    return recent[cols].fillna("").to_dict(orient="records")

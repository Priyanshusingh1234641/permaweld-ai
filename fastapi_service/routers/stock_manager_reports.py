"""Stock Manager daily Excel report ingestion — MASTER TASK v3, Stock
Manager Excel ingestion STEP 2.

Thin HTTP layer only — all real logic lives in
agent_core.stock_manager_reports (validation/parsing/matching/storage),
matching this codebase's existing stock_intelligence.py/data_accuracy.py
convention. RBAC for the upload endpoint is enforced at the Express
layer (server/src/routes/stockManagerReports.routes.ts,
requireRole("md","desk4") — the SAME STOCK_ROLES convention
stock.routes.ts already uses for the dispatch ledger); `uploaded_by`
below is trusted exactly the way doc_reader.py/stock.py already trust
Express-forwarded identity — FastAPI never independently verifies JWTs
anywhere in this codebase. Tally itself stays strictly read-only: this
module only ever reads stock_item_master for name/classification
lookups, never writes anything back to Tally.
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

router = APIRouter()


@router.post("/upload")
async def upload_report(file: UploadFile = File(...), uploaded_by: str = Form("unknown")) -> dict[str, Any]:
    from agent_core.stock_manager_reports.ingestion import ingest_report
    from agent_core.stock_manager_reports.validation import StockManagerFormatError

    data = await file.read()
    suffix = Path(file.filename or "report.xlsx").suffix or ".xlsx"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(data)
        tmp_path = tmp.name
    try:
        result = await run_in_threadpool(
            ingest_report, tmp_path, source_file_name=file.filename, uploaded_by=uploaded_by
        )
    except StockManagerFormatError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        Path(tmp_path).unlink(missing_ok=True)
    return result


@router.get("/latest")
def latest_report() -> dict[str, Any]:
    from agent_core.stock_manager_reports.freshness import compute_freshness, no_report_freshness
    from agent_core.stock_manager_reports.store import get_stock_report_store
    from datetime import date as _date

    report = get_stock_report_store().get_latest_report()
    if report is None:
        return {"available": False, "report": None, "freshness": no_report_freshness()}
    return {
        "available": True,
        "report": report,
        "freshness": compute_freshness(_date.fromisoformat(report["report_date"]), report.get("ingested_at")),
    }


@router.get("/dispatch")
def dispatch_rows(needs_review: bool | None = None) -> dict[str, Any]:
    from agent_core.stock_manager_reports.dispatch_store import get_dispatch_store
    from agent_core.stock_manager_reports.tally_link import annotate_tally_link_status

    rows = get_dispatch_store().list_all()
    if needs_review is not None:
        rows = [r for r in rows if r.get("needs_review") == needs_review]
    rows = annotate_tally_link_status(rows)
    return {"rows": rows, "count": len(rows)}

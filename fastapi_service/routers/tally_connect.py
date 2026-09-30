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
    from_date: str = "20220401"
    to_date: str | None = None


@router.post("/ingest-historical")
def ingest_historical(body: IngestHistoricalRequest):
    """Phase 27 — Automated Append-Only Tally Ingestion. Fetches real data
    from the live connector (same source as /sync-all) and appends only
    genuinely new records to the isolated historical store; never touches
    /sync-all's own existing behavior or any authoritative business file.
    Returns statistics only — never the raw ingested payload."""
    from agent_core.tally_history.ingestion import run_ingestion
    return run_ingestion(body.from_date, body.to_date)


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

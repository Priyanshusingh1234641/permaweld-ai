"""Unified Business Intelligence — Phase 37.

Thin router — all real composition happens in
agent_core.business_intelligence.service. Two things legitimately live at
this layer (not in agent_core): fetching quotation's own
intelligence_summary() and building the existing Recommendation Feed
(services/daily_summary.build_recommendation_feed) for cross-reference —
agent_core deliberately never imports fastapi_service (see
services/daily_summary.py's own note on why), so both are fetched here and
passed into the agent_core service as plain dicts — the exact same
"presentation-layer composition" split services/daily_summary.py already
uses for its own 4-agent composition.

Cached for 5 minutes (services/cache.get_or_set, the same helper
command_center.py's daily-briefing endpoint already uses) so a Command
Center render never re-dispatches every agent on each request — this
composes 4 agent dispatches plus 2 existing services, not a cheap call.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import get_or_set

router = APIRouter()


def _compute(canonical_customer_id: Optional[str]):
    from agent_core.business_intelligence.service import (
        UnauthorizedBusinessIntelligenceError,
        unified_business_intelligence,
    )
    from routers.agent_core_test import _dispatch
    from routers.quotation import intelligence_summary
    from services.daily_summary import build_recommendation_feed

    recommendation_feed = None
    try:
        sales = _dispatch("sales_intelligence_agent", "md", {"capabilities": ["SALES_SUMMARY", "GROWTH_ANALYSIS", "SALES_ANOMALIES", "SALES_RISK"]})
        outstanding = _dispatch("outstanding_agent", "md", {"capabilities": ["TOTAL_OUTSTANDING", "AGING_ANALYSIS", "OVERDUE_ANALYSIS", "RISK_ANALYSIS", "COLLECTION_PRIORITY", "TREND_ANALYSIS"]})
        stock = _dispatch("inventory_agent", "md", {"modes": ["SUMMARY", "LOW_STOCK"]})
        risks = _dispatch("business_monitoring_agent", "md", {"signals": ["revenue", "inventory_risk", "outstanding_risk", "sales_risk", "forecast_risk"]})
        recommendation_feed = build_recommendation_feed(sales, outstanding, stock, risks)
    except Exception:
        recommendation_feed = None  # dedup cross-reference is best-effort — never blocks the response

    try:
        quotation_summary = intelligence_summary()
    except Exception:
        quotation_summary = None  # honestly omitted, never assumed empty (service reports INSUFFICIENT_DATA)

    try:
        return unified_business_intelligence(
            role="md",
            canonical_customer_id=canonical_customer_id,
            quotation_summary=quotation_summary,
            recommendation_feed=recommendation_feed,
        )
    except UnauthorizedBusinessIntelligenceError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("")
@router.get("/")
def business_intelligence(canonical_customer_id: Optional[str] = Query(default=None)):
    cache_key = f"business-intelligence:{canonical_customer_id or ''}"
    data, _ = get_or_set(cache_key, 300, lambda: _compute(canonical_customer_id))
    return data

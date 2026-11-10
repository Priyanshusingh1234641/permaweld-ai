"""Smart Stock Calculator API — MASTER TASK v3, Part 4.

Thin HTTP layer only — all real logic lives in agent_core.stock_intelligence
(framework-agnostic, independently testable), same convention as
data_accuracy.py/stock_intelligence_service.py.

READ ONLY for /report. /check-alerts queues TEST MODE notifications only
(agent_core.notifications.test_mode_outbox — no real send path exists
anywhere in that module). md/desk4 only, matching the existing Stock
Intelligence role gate (agent_core/stock_intelligence/stock_intelligence_
service.py::ALLOWED_ROLES).
"""
from __future__ import annotations

from core import config  # noqa: F401
from fastapi import APIRouter, HTTPException

router = APIRouter()

ALLOWED_ROLES = ("md", "desk4")


def _require_allowed(role: str) -> None:
    if role not in ALLOWED_ROLES:
        raise HTTPException(status_code=403, detail=f"role '{role}' is not permitted to access Smart Stock (md/desk4 only)")


@router.get("/report")
def report(role: str):
    _require_allowed(role)
    # MASTER TASK v3, Stock Manager Excel ingestion STEP 2 — "stock qty
    # everywhere = latest Excel report": uses the stock manager's latest
    # Excel report whenever one exists, falling back to Tally's
    # stock_item_current only before any report has ever been received
    # (see get_production_smart_stock_plan()'s own docstring).
    from agent_core.stock_manager_reports.smart_stock_bridge import get_production_smart_stock_plan

    return get_production_smart_stock_plan()


@router.post("/check-alerts")
def check_alerts(role: str):
    """Computes the current plan and queues WATCH/CRITICAL/OUT_OF_STOCK
    notifications through the TEST MODE outbox only (deduped per item per
    day — see stock_alert_notifier.py's own docstring for why this is
    deliberately NOT wired into the general Alert Center's real-email
    notification path yet). Called by the scheduler after the daily Tally
    sync, and available here for an on-demand re-check."""
    _require_allowed(role)
    from agent_core.stock_intelligence.stock_alert_notifier import build_and_queue_stock_alerts
    from agent_core.stock_manager_reports.smart_stock_bridge import get_production_smart_stock_plan

    plan = get_production_smart_stock_plan()
    return build_and_queue_stock_alerts(plan)

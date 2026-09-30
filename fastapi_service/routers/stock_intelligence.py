"""Smart Stock Intelligence API — Smart Features Phase 4.

Thin HTTP layer only — all real logic lives in agent_core.stock_intelligence
(framework-agnostic, independently testable). Role re-checked here as
defense-in-depth even though Express already gates it
(server/src/routes/stockIntelligence.routes.ts), matching this codebase's
existing convention.

READ ONLY — no endpoint here can modify stock, Tally, or create a
purchase/dispatch.
"""
from __future__ import annotations

from core import config  # noqa: F401
from fastapi import APIRouter, HTTPException

router = APIRouter()


def _require_stock_role(role: str) -> None:
    if role not in ("md", "desk4"):
        raise HTTPException(status_code=403, detail=f"role '{role}' is not permitted to access Stock Intelligence (md/desk4 only)")


@router.get("/current")
def current(role: str):
    _require_stock_role(role)
    from agent_core.stock_intelligence.stock_intelligence_service import (
        UnauthorizedStockIntelligenceError,
        get_current_stock_intelligence,
    )

    try:
        return get_current_stock_intelligence(role=role)
    except UnauthorizedStockIntelligenceError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.get("/comparison")
def comparison(role: str):
    _require_stock_role(role)
    from agent_core.stock_intelligence.stock_comparison import get_stock_comparison

    return get_stock_comparison()


@router.get("/dispatch-trends")
def dispatch_trends(role: str):
    """Phase 12, Part 4 — read-only, deterministic consumption trends built
    from the real Dispatch Log. No purchase, Tally entry, or stock
    adjustment can result from this endpoint."""
    _require_stock_role(role)
    from agent_core.stock_intelligence.dispatch_trends import build_dispatch_consumption_trends

    return build_dispatch_consumption_trends()

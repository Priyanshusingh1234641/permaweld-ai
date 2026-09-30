"""Outstanding Intelligence API — Smart Features Phase 3.

Thin HTTP layer only — all real logic lives in agent_core.outstanding_intelligence
(framework-agnostic, independently testable). Role re-checked here as
defense-in-depth even though Express already gates it
(server/src/routes/outstandingIntelligence.routes.ts), matching this
codebase's existing convention (agent_core_test.py, daily_snapshot.py).

READ ONLY — no endpoint here can modify outstanding, invoices, balances, or
Tally, and none can send a message or execute a payment.
"""
from __future__ import annotations

from core import config  # noqa: F401
from fastapi import APIRouter, HTTPException

router = APIRouter()


def _require_accounts_role(role: str) -> None:
    if role not in ("md", "desk3"):
        raise HTTPException(status_code=403, detail=f"role '{role}' is not permitted to access Outstanding Intelligence (md/desk3 only)")


def _require_md(role: str) -> None:
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role '{role}' is not permitted to access this endpoint (md only)")


@router.get("/current")
def current(role: str):
    _require_accounts_role(role)
    from agent_core.outstanding_intelligence.outstanding_intelligence_service import (
        UnauthorizedOutstandingIntelligenceError,
        get_current_outstanding_intelligence,
    )

    try:
        return get_current_outstanding_intelligence(role=role)
    except UnauthorizedOutstandingIntelligenceError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.get("/comparison")
def comparison(role: str):
    _require_md(role)
    from agent_core.outstanding_intelligence.outstanding_comparison import get_outstanding_comparison_with_direction

    return get_outstanding_comparison_with_direction()

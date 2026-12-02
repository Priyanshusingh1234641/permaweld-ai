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


@router.get("/payables")
def payables(role: str):
    """MD-priority reconciliation pass (2026-12-02) — "outstanding
    (receivables + payables)": receivables already has the mature
    outstanding_intelligence system above (/current, /comparison);
    payables (Sundry Creditors) had no real endpoint anywhere in this
    app. Reuses the real, Tally-synced ledger-level builder (same group-
    hierarchy resolution /current's own receivables figure is built on
    — agent_core.tally_history.outstanding_rollup), parent="Sundry
    Creditors" instead of "Sundry Debtors". Per-bill ageing is honestly
    omitted — this company's historical store only ingests Bills
    Receivable (no "Bills Payable" entity exists to age from); a
    per-vendor CURRENT balance is the real figure available."""
    _require_accounts_role(role)
    from agent_core.tally_history.data_as_of import get_tally_data_as_of_date
    from agent_core.tally_history.outstanding_rollup import build_ledger_level_outstanding_from_store

    rows = build_ledger_level_outstanding_from_store(parent="Sundry Creditors")
    rows_sorted = sorted(rows, key=lambda r: r["closing_balance"], reverse=True)
    return {
        "total_payables": sum(r["closing_balance"] for r in rows) if rows else None,
        "total_vendors": len(rows) if rows else None,
        "top_payables": [{"vendor": r["ledger_name"], "amount": r["closing_balance"]} for r in rows_sorted[:10]],
        "rows": rows_sorted,
        "ageing_available": False,
        "as_of": get_tally_data_as_of_date(),
    }

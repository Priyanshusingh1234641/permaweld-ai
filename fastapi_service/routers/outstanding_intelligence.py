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
    from agent_core.tally_history.bills_current import PAYABLE, headline_for
    from agent_core.tally_history.data_as_of import get_tally_data_as_of_date
    from agent_core.tally_history.outstanding_rollup import build_ledger_level_outstanding_from_store

    rows = build_ledger_level_outstanding_from_store(parent="Sundry Creditors")
    rows_sorted = sorted(rows, key=lambda r: r["closing_balance"], reverse=True)

    # `total_payables` is Tally's own Balance Sheet group total, NOT the
    # sum of these ledger rows.
    #
    # Fixed 2026-12-09. This endpoint summed the per-vendor ledger
    # closing balances, which is precisely the approach the owner ruled
    # out on 2026-11-05 (recorded in tally_mcp.
    # get_balance_sheet_group_totals): "stop rebuilding the group total
    # from ledgers -- read it directly from Tally's own report instead,
    # and use ledger-level data only for party-wise detail (top parties,
    # ageing), never as the total." The docstring above claims this
    # mirrors "/current's own receivables figure", and it did once --
    # but /current stopped being built that way on 2026-12-07, when the
    # Balance Sheet ledger balance became the headline on both sides
    # (reference/OUTSTANDING_HEADLINE_SOURCE.md). This endpoint was
    # never brought along.
    #
    # Measured live 2026-12-09: the ledger sum reported 30,92,575.53
    # over 40 vendors while Tally's Sundry Creditors was 17,06,449.04 --
    # an overstatement of 13,86,126.49 (81%), shown to the MD as the
    # "Total Payables" card on the Outstanding page.
    #
    # The ledger sum is NOT discarded: it stays as `ledger_level_sum`
    # with its own reconciling difference, so the gap stays inspectable
    # instead of silently disappearing. Per-vendor rows are unchanged --
    # they were always the legitimate use of this builder.
    headline = headline_for(PAYABLE)
    ledger_level_sum = sum(r["closing_balance"] for r in rows) if rows else None
    available = bool(headline.get("available"))
    total_payables = headline.get("amount") if available else None

    return {
        "total_payables": total_payables,
        # Never silently substituted: an unavailable headline reads as
        # None plus a reason, never as the ledger sum (on payables that
        # substitution was an 81% error today, and the headline-source
        # doc records a 402% case).
        "total_payables_source": headline.get("source"),
        "total_payables_synced_at": headline.get("synced_at"),
        "total_payables_unavailable_reason": None if available else headline.get("reason"),
        "ledger_level_sum": ledger_level_sum,
        "ledger_level_difference": (
            round(ledger_level_sum - total_payables, 2)
            if ledger_level_sum is not None and total_payables is not None
            else None
        ),
        "total_vendors": len(rows) if rows else None,
        "top_payables": [{"vendor": r["ledger_name"], "amount": r["closing_balance"]} for r in rows_sorted[:10]],
        "rows": rows_sorted,
        "ageing_available": False,
        "as_of": get_tally_data_as_of_date(),
    }

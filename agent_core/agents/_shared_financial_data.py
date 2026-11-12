"""Shared, lazily-imported financial/business data accessors used by both
FinancialAgent and BusinessMonitoringAgent, so the single authoritative
outstanding source (smart_accounts.calculate_outstanding_analysis(), see
Fix 1 / F9 in reference/SYSTEM_TEST_PROGRESS.md) exists in exactly one
place rather than being duplicated across two agents.

Not part of the public agent_core API — internal to agent_core.agents.
"""
from __future__ import annotations

from typing import Any


def load_correct_outstanding() -> dict[str, Any] | None:
    """Fix 1 (F9, 2026-11-12) — this used to read utils/outstanding_loader.py's
    category/aging pivot sheet (sheet2), which only ever existed in the
    now-archived Excel workbook. Since the owner's `DATA_SOURCE=tally`
    decision, Tally-sourced sheet1 data makes `load_outstanding()` return
    sheet2 as a permanently empty DataFrame (see that module's own
    docstring) — so this function was silently returning None
    (DATA_NOT_AVAILABLE) to every caller (FinancialAgent's
    get_financial_summary JARVIS tool, BusinessMonitoringAgent) on any
    process started after that change.

    Now the ONE shared function every TOTAL-outstanding surface in this
    app is meant to call: smart_accounts.calculate_outstanding_analysis(),
    which itself prefers Tally's own Balance Sheet "Sundry Debtors" group
    total (tally_mcp.get_balance_sheet_group_totals(), owner decision
    2026-11-05) over any ledger/bill-wise reconstruction. `by_category`
    (a business-unit pivot) has no Tally equivalent and is honestly
    returned empty, never fabricated — same convention
    utils/outstanding_loader.py's own sheet2 already used for this.
    `by_aging_bucket` is also honestly empty whenever Tally's bill-wise
    ageing is unavailable (`ageing_available` False) — summing an empty
    dict is a harmless no-op for both existing callers' aging-bucket
    threshold checks, never a fabricated figure.
    """
    from smart_accounts import calculate_outstanding_analysis

    result = calculate_outstanding_analysis()
    if result.get("total_outstanding") is None:
        return None

    by_aging_bucket = result.get("bill_wise_aging") if result.get("ageing_available") else {}

    return {
        "total_outstanding": float(result["total_outstanding"]),
        "source": result.get("source"),
        "by_category": {},
        "by_aging_bucket": by_aging_bucket or {},
    }


def load_forecast() -> dict[str, Any]:
    """Real chronological revenue series + moving-average forecast, from
    forecasting.py (root) — reads data/permaweld.db, which is only updated
    on-demand (see freshness_warning())."""
    from forecasting import forecast_next_month_revenue

    result = forecast_next_month_revenue()
    return {k: v for k, v in result.items() if k != "monthly_data"}


def forecast_freshness_warning() -> str | None:
    import os
    import time
    from pathlib import Path

    # Resolved relative to this file's own location (agent_core/agents/),
    # not the process's current working directory — the live FastAPI
    # process runs with cwd=fastapi_service/, so a bare "data/permaweld.db"
    # silently resolves to the wrong path there. forecasting.py itself
    # avoids this by hardcoding an absolute path; this mirrors that but
    # portably (repo-root-relative rather than machine-specific).
    repo_root = Path(__file__).resolve().parents[2]
    db_path = repo_root / "data" / "permaweld.db"
    if not db_path.exists():
        return "data/permaweld.db not found — forecast source unavailable"
    age_days = (time.time() - os.path.getmtime(db_path)) / 86400
    if age_days > 14:
        return (
            f"data/permaweld.db was last modified {age_days:.0f} days ago — "
            "this DB is only updated by an on-demand sync (POST /api/live-sync/sync), "
            "not automatically. Treat this as potentially stale."
        )
    return None


def load_stock_summary() -> dict[str, Any]:
    from utils.stock_loader import get_stock_summary

    return get_stock_summary()

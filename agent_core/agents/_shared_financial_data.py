"""Shared, lazily-imported financial/business data accessors used by both
FinancialAgent and BusinessMonitoringAgent, so the "use the verified-correct
outstanding source, not the broken smart_accounts one" fix (see
PHASE2_PREFLIGHT_REPORT.md Issue 8) exists in exactly one place rather than
being duplicated across two agents.

Not part of the public agent_core API — internal to agent_core.agents.
"""
from __future__ import annotations

from typing import Any


def load_correct_outstanding() -> dict[str, Any] | None:
    """Uses utils/outstanding_loader.py's pre-aggregated category/aging
    summary sheet (a pivot table already built into the Excel workbook
    itself, not derived by any parsing logic in this codebase) — NOT
    smart_accounts.calculate_outstanding_analysis(), which is confirmed
    broken (always returns 0) due to a header-row bug. See
    PHASE2_PREFLIGHT_REPORT.md Issue 8 for the full investigation.
    """
    import pandas as pd
    from utils.outstanding_loader import load_outstanding

    result = load_outstanding()
    sheet2 = result.get("sheet2") if isinstance(result, dict) else None
    if sheet2 is None or sheet2.empty or "category" not in sheet2.columns:
        return None

    total_row = sheet2[sheet2["category"].astype(str).str.strip().str.lower() == "total"]
    if total_row.empty:
        return None
    row = total_row.iloc[0]

    aging_cols = [c for c in sheet2.columns if c not in ("category", "Grand total")]
    by_aging = {c: float(row[c]) for c in aging_cols if pd.notna(row[c])}

    by_category = {}
    for _, r in sheet2.iterrows():
        cat = str(r["category"]).strip()
        if cat.lower() == "total":
            continue
        by_category[cat] = float(r["Grand total"]) if pd.notna(r["Grand total"]) else 0.0

    return {
        "total_outstanding": float(row["Grand total"]) if pd.notna(row["Grand total"]) else 0.0,
        "by_category": by_category,
        "by_aging_bucket": by_aging,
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

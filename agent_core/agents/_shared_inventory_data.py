"""Shared, lazily-imported inventory data accessors used by InventoryAgent
(and, for the excess/slow-moving signal, BusinessMonitoringAgent). Kept in
one place so the "which source for which capability" decisions documented
in INVENTORY_AGENT_CAPABILITY_REPORT.md exist exactly once.

Not part of the public agent_core API — internal to agent_core.agents.
"""
from __future__ import annotations

from typing import Any


def load_stock_summary() -> dict[str, Any]:
    """Live, real. utils/stock_loader.get_stock_summary()."""
    from utils.stock_loader import get_stock_summary

    return get_stock_summary()


def load_combined_stock_df():
    """Live, real. 140 products, category/sub_category/current_stock — no
    monetary value (see load_stock_value_from_sqlite for that)."""
    from utils.stock_loader import get_combined_stock_df

    return get_combined_stock_df()


def load_dispatch_df():
    """Live, real movement data — the ONLY reliable movement source (the
    'dispatched' column on the combined stock df is confirmed unreliable,
    only 1 of 140 rows populated — see INVENTORY_AGENT_CAPABILITY_REPORT.md)."""
    from utils.stock_loader import get_dispatch_df

    return get_dispatch_df()


def _tally_closing_stock_group_total() -> float | None:
    """Owner decision (2026-11-05) — STEP 2/3. ORIGINALLY sourced from
    the Balance Sheet's own "Closing Stock" line
    (tally_mcp.get_balance_sheet_group_totals()) on the same "read it
    from Tally's own report, don't rebuild it" principle established for
    Sundry Debtors/Creditors. STEP 3's investigation then found that
    SPECIFIC line is not actually date-scoped at all — confirmed live,
    twice: querying it with SVTODATE=31-Mar-2026 and again with today's
    date returned the IDENTICAL value (Rs 1,81,79,262.38) despite ~7
    months of real activity between them. The plain, non-exploded
    "Stock Summary" REPORTNAME, by contrast, IS reliably date-scoped
    (confirmed: Rs 1,81,29,429.20 as of 31-Mar-2026 vs Rs 54,33,694.46 as
    of 9-Oct-2026/today — a real, large, date-correct difference) — see
    tally_mcp.get_stock_summary_total_value()'s own docstring (added for
    STEP 3's stock_movement_note) for the full live-confirmed detail.
    Switched to that function here too, so the app's own CURRENT stock
    value (dashboard/`/stock`/JARVIS) is never the broken Balance-Sheet
    figure — same underlying fix, now applied everywhere stock value is
    shown, not just in the STEP 3 explanation block."""
    try:
        import tally_mcp
        from datetime import date as _date

        today = _date.today()
        fy_start_year = today.year if today.month >= 4 else today.year - 1
        from_date = f"{fy_start_year}-04-01"
        to_date = today.strftime("%Y-%m-%d")
        result = tally_mcp.get_stock_summary_total_value(from_date, to_date)
        if result.get("status") != "success":
            return None
        return result.get("total_value")
    except Exception:  # noqa: BLE001
        return None


def load_stock_value_from_tally() -> dict[str, Any] | None:
    """Owner decision (2026-11-05) — Tally-only mode. Real, FRESH stock
    value straight from Tally's own closing_value (same data
    utils.stock_loader now serves as the primary stock source) —
    supersedes load_stock_value_from_sqlite() below, which read a
    separate, ~107-day-stale SQLite snapshot because the live Excel
    stock source never had a value field at all. Returns None if Tally
    has no stock_item_current data (never fabricates a value).

    total_value is the AUTHORITATIVE figure — Tally's own plain "Stock
    Summary" report (see _tally_closing_stock_group_total() above — the
    one confirmed correctly date-scoped, NOT the Balance Sheet's
    "Closing Stock" line) when reachable, falling back to the item-level
    sum only if that report call fails. by_category/row_count stay
    item-level detail either way; item_level_sum + reconciliation_diff
    make the gap between the two explicit rather than silently
    disagreeing."""
    try:
        from agent_core.tally_history.stock_summary import build_stock_summary_from_store

        summary = build_stock_summary_from_store()
    except Exception:  # noqa: BLE001
        return None
    items = [i for i in summary["items"] if not i["is_service_item"]]
    if not items:
        return None

    by_category: dict[str, float] = {}
    for item in items:
        by_category[item["business_unit"]] = by_category.get(item["business_unit"], 0.0) + item["value"]

    item_level_sum = sum(i["value"] for i in items)
    group_total = _tally_closing_stock_group_total()
    total_value = group_total if group_total is not None else item_level_sum

    return {
        "total_value": total_value,
        "row_count": len(items),
        "by_category": by_category,
        "source": "tally_stock_summary" if group_total is not None else "tally_item_level_fallback",
        "item_level_sum": item_level_sum,
        "reconciliation_diff": (total_value - item_level_sum) if group_total is not None else None,
    }


def stock_value_tally_data_as_of() -> str | None:
    """The real latest-voucher date behind the Tally stock source, for
    freshness badges — mirrors utils.sales_loader.get_sales_tally_data_
    as_of()."""
    try:
        from agent_core.tally_history.data_as_of import get_tally_data_as_of_date

        return get_tally_data_as_of_date()
    except Exception:  # noqa: BLE001
        return None


def load_stock_value_from_sqlite() -> dict[str, Any] | None:
    """The ONLY source with a monetary value field — data/permaweld.db's
    stock table (Tally-derived, SQLite). Real but stale (~107 days as of
    this phase — see capability report). Returns None if the DB or table
    isn't reachable, never fabricates a value.
    """
    import sqlite3
    from pathlib import Path

    import pandas as pd

    repo_root = Path(__file__).resolve().parents[2]
    db_path = repo_root / "data" / "permaweld.db"
    if not db_path.exists():
        return None
    try:
        conn = sqlite3.connect(str(db_path))
        try:
            df = pd.read_sql_query(
                "SELECT product_name, category, quantity, rate, value, closing_bal, last_updated FROM stock",
                conn,
            )
        finally:
            conn.close()
    except Exception:
        return None
    if df.empty:
        return None

    total_value = float(pd.to_numeric(df["value"], errors="coerce").fillna(0).sum())
    by_category = (
        df.assign(value=pd.to_numeric(df["value"], errors="coerce").fillna(0))
        .groupby("category")["value"].sum().sort_values(ascending=False)
    )
    return {
        "total_value": total_value,
        "row_count": len(df),
        "by_category": {str(k): float(v) for k, v in by_category.items()},
        "last_updated_sample": str(df["last_updated"].max()) if "last_updated" in df.columns else None,
    }


def stock_sqlite_freshness_warning() -> str | None:
    import os
    import time
    from pathlib import Path

    repo_root = Path(__file__).resolve().parents[2]
    db_path = repo_root / "data" / "permaweld.db"
    if not db_path.exists():
        return "data/permaweld.db not found — stock value source unavailable"
    age_days = (time.time() - os.path.getmtime(db_path)) / 86400
    if age_days > 14:
        return (
            f"data/permaweld.db was last modified {age_days:.0f} days ago — "
            "this DB is only updated by an on-demand sync (POST /api/live-sync/sync), "
            "not automatically. Stock value figures may not reflect current reality."
        )
    return None


def load_demand_forecast():
    """Real row-level data (SQLite), but the demand figure itself is a
    fixed-percentage formula, not derived from real velocity — see
    forecasting.py::predict_stock_demand() and the capability report's
    'real vs estimated' table. Returns a DataFrame (possibly empty)."""
    from forecasting import predict_stock_demand

    return predict_stock_demand()


def compute_dispatch_totals_by_product() -> dict[str, float]:
    """Real. Sums dispatched quantity per product from the 115-row
    dispatch log — the basis for slow/fast-moving classification."""
    import pandas as pd

    df = load_dispatch_df()
    if df.empty or "product" not in df.columns or "qty" not in df.columns:
        return {}
    qty = pd.to_numeric(df["qty"], errors="coerce").fillna(0)
    totals = df.assign(qty=qty).groupby("product")["qty"].sum()
    return {str(k): float(v) for k, v in totals.items()}


def stock_count_threshold_findings(low_stock: int, out_of_stock: int) -> list[dict[str, Any]]:
    """MASTER TASK v3, Item 8d (2026-11-10) — the ONE place the out_of_
    stock_high/low_stock_elevated threshold rule is computed.
    InventoryAgent._check_low_stock() and BusinessMonitoringAgent._check_
    inventory() each had their own byte-identical copy of this exact
    comparison (confirmed identical — same thresholds, same message
    wording, same value/threshold fields — before extracting it here);
    both now call this instead. Returns at most one finding (out-of-stock
    takes priority over low-stock, matching the original if/elif in both
    callers) — never a "signal"/agent-specific key, since that bookkeeping
    belongs to each caller, not to this shared rule."""
    from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS

    if out_of_stock >= DEFAULT_THRESHOLDS.OUT_OF_STOCK_COUNT_THRESHOLD:
        return [{
            "type": "out_of_stock_high",
            "severity": "high",
            "message": f"{out_of_stock} products are fully out of stock.",
            "value": out_of_stock,
            "threshold": DEFAULT_THRESHOLDS.OUT_OF_STOCK_COUNT_THRESHOLD,
        }]
    if low_stock >= DEFAULT_THRESHOLDS.LOW_STOCK_COUNT_THRESHOLD:
        return [{
            "type": "low_stock_elevated",
            "severity": "medium",
            "message": f"{low_stock} products are low on stock.",
            "value": low_stock,
            "threshold": DEFAULT_THRESHOLDS.LOW_STOCK_COUNT_THRESHOLD,
        }]
    return []

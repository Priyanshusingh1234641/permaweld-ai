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


def load_stock_value_from_tally() -> dict[str, Any] | None:
    """Owner decision (2026-11-05) — Tally-only mode. Real, FRESH stock
    value straight from Tally's own closing_value (same data
    utils.stock_loader now serves as the primary stock source) —
    supersedes load_stock_value_from_sqlite() below, which read a
    separate, ~107-day-stale SQLite snapshot because the live Excel
    stock source never had a value field at all. Returns None if Tally
    has no stock_item_current data (never fabricates a value)."""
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

    return {
        "total_value": sum(i["value"] for i in items),
        "row_count": len(items),
        "by_category": by_category,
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

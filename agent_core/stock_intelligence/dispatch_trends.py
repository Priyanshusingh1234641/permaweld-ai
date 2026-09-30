"""Dispatch Consumption Trends — Smart Features Phase 12, Part 4.

Read-only, deterministic. Uses ONLY utils.stock_loader.get_dispatch_df()
— the exact same real Dispatch Log InventoryAgent._fast_moving() and
_no_recent_movement() already read (agent_core/agents/inventory_agent.py)
— no new data source. Does NOT reuse `velocity_score` from anywhere in this
codebase: that field (import_planning.py) buckets stock VALUE, not actual
dispatch quantity over time, and using it here would misrepresent it as
something it isn't (the exact HEURISTIC-mislabeling risk
components/ui/badge.tsx's own SourceBadge documentation warns against).

The Dispatch Log in this environment is a fixed historical window (115 rows,
2026-04-01 to 2026-06-26 at last check) — it is not continuously updated, so
every trend here is scoped honestly to "within the available window," never
presented as a live/current trend.
"""
from __future__ import annotations

from typing import Any


def build_dispatch_consumption_trends() -> dict[str, Any]:
    import pandas as pd

    from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS
    from utils.stock_loader import get_dispatch_df

    df = get_dispatch_df()
    if df is None or df.empty or "inv_date" not in df.columns or "qty" not in df.columns or "product" not in df.columns:
        return {"status": "DATA_NOT_AVAILABLE", "reason": "No dispatch log data found."}

    df = df.dropna(subset=["inv_date"]).copy()
    if df.empty:
        return {"status": "DATA_NOT_AVAILABLE", "reason": "Dispatch log has no rows with a valid date."}

    date_min = df["inv_date"].min()
    date_max = df["inv_date"].max()

    # Weekly aggregate series over the real, full available range. A week
    # with zero dispatches is a real observed zero, not a gap-fill.
    weekly = df.set_index("inv_date").resample("W-MON")["qty"].sum()
    weekly_totals = [{"week_starting": idx.strftime("%Y-%m-%d"), "total_qty": float(v)} for idx, v in weekly.items()]

    # Per-product: split the available window at its midpoint and compare
    # real dispatched quantity in each half. A product with too few distinct
    # dispatch dates to say anything meaningful is reported DATA_NOT_AVAILABLE,
    # not guessed.
    midpoint = date_min + (date_max - date_min) / 2
    min_events = DEFAULT_THRESHOLDS.DISPATCH_TREND_MIN_EVENTS
    change_pct = DEFAULT_THRESHOLDS.DISPATCH_TREND_CHANGE_PERCENT

    products: list[dict[str, Any]] = []
    for product, grp in df.groupby("product"):
        if not str(product).strip():
            continue
        distinct_dates = int(grp["inv_date"].nunique())
        if distinct_dates < min_events:
            products.append(
                {
                    "product": product,
                    "status": "DATA_NOT_AVAILABLE",
                    "reason": (
                        f"Only {distinct_dates} recorded dispatch date(s) — below the "
                        f"{min_events}-event confidence floor for calling a trend."
                    ),
                }
            )
            continue

        earlier_half = float(grp.loc[grp["inv_date"] <= midpoint, "qty"].sum())
        recent_half = float(grp.loc[grp["inv_date"] > midpoint, "qty"].sum())
        if earlier_half <= 0:
            trend = "INCREASING" if recent_half > 0 else "STEADY"
        else:
            pct_change = ((recent_half - earlier_half) / earlier_half) * 100
            if pct_change >= change_pct:
                trend = "INCREASING"
            elif pct_change <= -change_pct:
                trend = "DECREASING"
            else:
                trend = "STEADY"

        products.append(
            {
                "product": product,
                "data_quality": "real",
                "trend": trend,
                "earlier_half_qty": earlier_half,
                "recent_half_qty": recent_half,
                "distinct_dispatch_dates": distinct_dates,
            }
        )

    products.sort(key=lambda p: str(p.get("product", "")))

    return {
        "data_quality": "real",
        "coverage_note": (
            f"Based on the full available Dispatch Log range: {date_min.date()} to {date_max.date()}. "
            "This is a fixed historical window, not a live/current trend — it has not been updated since "
            "the end date above."
        ),
        "trend_classification_rule": (
            f"A product needs at least {min_events} distinct dispatch dates to be classified at all. "
            f"The available window is then split at its midpoint; a {change_pct:.0f}%+ change between the "
            "earlier and more recent half is INCREASING/DECREASING, otherwise STEADY."
        ),
        "weekly_totals": weekly_totals,
        "products": products,
    }

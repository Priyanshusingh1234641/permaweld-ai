"""Shared, lazily-imported sales data accessors for SalesIntelligenceAgent
(and, if a future signal needs it, BusinessMonitoringAgent). Kept in one
place per the pattern established by _shared_financial_data.py /
_shared_inventory_data.py.

All functions here build on utils/sales_loader.py (the real, live Excel
source — see SALES_DATA_AUDIT.md) — NOT agents/sales_agent.py, which is
confirmed broken and unreachable from the live app.
"""
from __future__ import annotations

from typing import Any


def load_all_years_combined():
    """Concatenates every fiscal year's sheet into one DataFrame — real,
    live, 3,309 rows as of this phase's audit (grows as new years are
    added). This is the basis for every capability below."""
    import pandas as pd
    from utils.sales_loader import get_available_years, load_register_by_year

    years = get_available_years()
    frames = [load_register_by_year(y) for y in years]
    frames = [f for f in frames if f is not None and not f.empty]
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def sales_freshness_warning(df=None) -> str | None:
    """Real freshness check against the actual max date in the sales
    register — not a file-mtime guess. See SALES_DATA_AUDIT.md."""
    import pandas as pd
    from datetime import datetime

    if df is None:
        df = load_all_years_combined()
    if df is None or df.empty or "date" not in df.columns:
        return None
    dates = pd.to_datetime(df["date"], errors="coerce")
    if not dates.notna().any():
        return None
    max_date = dates.max()
    age_days = (datetime.now() - max_date.to_pydatetime()).days
    if age_days > 30:
        return (
            f"Most recent sales record is {max_date.date()} — {age_days} days old. "
            "The current fiscal year's sheet may simply be incomplete-to-date rather "
            "than missing data; treat recent-period figures with that in mind."
        )
    return None


def compute_concentration_risk(df=None, customer_threshold_pct: float = 30.0, category_threshold_pct: float = 60.0) -> list[dict[str, Any]]:
    """Shared by SalesIntelligenceAgent and BusinessMonitoringAgent's
    'sales_risk' signal — one rule, not duplicated. Real, deterministic:
    flags the single top client/category if its share of total revenue
    meets or exceeds the given threshold."""
    import pandas as pd

    if df is None:
        df = load_all_years_combined()
    if df is None or df.empty:
        return []

    revenue_col = "gross_total" if "gross_total" in df.columns else "value"
    revenue = pd.to_numeric(df[revenue_col], errors="coerce").fillna(0)
    total = float(revenue.sum())
    if total <= 0:
        return []

    findings: list[dict[str, Any]] = []
    if "client_name" in df.columns:
        by_client = df.assign(_rev=revenue).groupby("client_name")["_rev"].sum()
        top_client = by_client.idxmax()
        top_pct = float(by_client.max()) / total * 100
        if top_pct >= customer_threshold_pct:
            findings.append({
                "type": "customer_concentration",
                "severity": "medium",
                "message": f"'{top_client}' accounts for {top_pct:.0f}% of total sales revenue.",
                "value": round(top_pct, 1),
                "threshold": customer_threshold_pct,
            })

    if "product_category" in df.columns:
        by_cat = df.assign(_rev=revenue).groupby("product_category")["_rev"].sum()
        top_cat = by_cat.idxmax()
        top_cat_pct = float(by_cat.max()) / total * 100
        if top_cat_pct >= category_threshold_pct:
            findings.append({
                "type": "product_concentration",
                "severity": "medium",
                "message": f"'{top_cat}' category accounts for {top_cat_pct:.0f}% of total sales revenue.",
                "value": round(top_cat_pct, 1),
                "threshold": category_threshold_pct,
            })

    return findings


def monthly_revenue_series(df=None):
    """A REAL chronological year-month time series (unlike
    smart_accounts.calculate_pl()'s month-name-only, cross-year-summed
    series) — built directly from the full sales register, not the
    separate, partially-synced SQLite path forecasting.py uses. Returns a
    pandas Series indexed by 'YYYY-MM' string, values = summed gross_total.
    """
    import pandas as pd

    if df is None:
        df = load_all_years_combined()
    if df is None or df.empty:
        return None
    dates = pd.to_datetime(df["date"], errors="coerce")
    revenue_col = "gross_total" if "gross_total" in df.columns else "value"
    revenue = pd.to_numeric(df[revenue_col], errors="coerce").fillna(0)
    valid = dates.notna()
    if not valid.any():
        return None
    period = dates[valid].dt.to_period("M").astype(str)
    series = revenue[valid].groupby(period).sum().sort_index()
    return series


def monthly_partial_safe_comparison(df=None) -> dict | None:
    """Master task Part 1 fix — a revenue comparison that never compares a
    full previous month against a still-accumulating current month. The
    original bug (monthly_revenue_series()-based last-vs-previous
    comparison in sales_intelligence_agent._detect_anomalies) compared
    June's PARTIAL total against May's COMPLETE total, which made a
    perfectly normal in-progress month look like an 84%+ crash — the
    function's own comment acknowledged "the very last entry may be a
    partial in-progress month" but never actually corrected for it.

    This compares the SAME number of calendar days at the START of each
    month: day 1..N of the latest month that has any real transactions,
    against day 1..N of the month immediately before it (N = the day-of-
    month of the latest real transaction) — so both sides cover an
    equally "complete" window, never a full month against a partial one.
    Returns None when there isn't at least one day of real data in the
    prior month to compare against (never fabricates a comparison)."""
    import pandas as pd

    if df is None:
        df = load_all_years_combined()
    if df is None or df.empty:
        return None
    dates = pd.to_datetime(df["date"], errors="coerce")
    revenue_col = "gross_total" if "gross_total" in df.columns else "value"
    revenue = pd.to_numeric(df[revenue_col], errors="coerce").fillna(0)
    valid = dates.notna()
    if not valid.any():
        return None
    d = dates[valid]
    r = revenue[valid]

    latest_date = d.max()
    latest_month_start = latest_date.replace(day=1)
    days_elapsed = latest_date.day
    prev_month_end = latest_month_start - pd.Timedelta(days=1)
    prev_month_start = prev_month_end.replace(day=1)
    # Same day-count window at the start of the previous month — never
    # the previous month's full total.
    prev_window_end = prev_month_start + pd.Timedelta(days=days_elapsed - 1)
    if prev_window_end > prev_month_end:
        prev_window_end = prev_month_end  # previous month shorter than N days (e.g. Feb)

    current_mask = (d >= latest_month_start) & (d <= latest_date)
    prev_mask = (d >= prev_month_start) & (d <= prev_window_end)
    if not prev_mask.any():
        return None

    current_sum = float(r[current_mask].sum())
    prev_sum = float(r[prev_mask].sum())
    change_pct = ((current_sum - prev_sum) / prev_sum * 100) if prev_sum else None

    return {
        "data_quality": "real",
        "comparison_type": "month_to_date_vs_same_days_previous_month",
        "days_compared": int(days_elapsed),
        "current_period_label": latest_month_start.strftime("%B %Y"),
        "current_period_revenue": current_sum,
        "current_period_through": latest_date.strftime("%Y-%m-%d"),
        "previous_period_label": prev_month_start.strftime("%B %Y"),
        "previous_period_revenue": prev_sum,
        "previous_period_through": prev_window_end.strftime("%Y-%m-%d"),
        "change_pct": round(change_pct, 1) if change_pct is not None else None,
        "note": (
            f"Compares the first {days_elapsed} day(s) of each month only, so both periods are equally "
            "complete — never a full month compared against a still-in-progress one."
        ),
    }


def most_recent_recorded_day(df=None) -> dict:
    """Real revenue for the most recent day present in the live sales
    register. A FILTER over existing real rows, not a new calculation.

    Moved here from fastapi_service/services/daily_summary.py during Smart
    Features Phase 2 so agent_core/snapshots/snapshot_capture.py can reuse
    the identical logic without fastapi_service importing the other way
    (agent_core must not depend on fastapi_service — see
    SMART_PHASE2_IMPLEMENTATION_REPORT.md). daily_summary.py's
    compute_most_recent_sales_day() is now a thin wrapper around this
    function; its name, signature, and behavior are unchanged, so Phase 1's
    tests remain valid without modification.

    Deliberately labeled by its own actual date rather than assumed to be
    literally "today": the sales register is not guaranteed to carry
    same-day entries, and silently presenting a stale date's revenue as
    "today's sales" would be exactly the kind of fabrication the Data
    Authority Rule prohibits. `is_today` lets the caller decide the label;
    `note` explains the gap when the two differ.
    """
    try:
        import pandas as pd
        from datetime import datetime

        if df is None:
            df = load_all_years_combined()
        if df is None or df.empty or "date" not in df.columns:
            return {"status": "DATA_NOT_AVAILABLE"}

        revenue_col = "gross_total" if "gross_total" in df.columns else "value"
        dates = pd.to_datetime(df["date"], errors="coerce")
        revenue = pd.to_numeric(df[revenue_col], errors="coerce").fillna(0)
        valid = dates.notna()
        if not valid.any():
            return {"status": "DATA_NOT_AVAILABLE"}

        max_date = dates[valid].max().date()
        today = datetime.now().date()
        day_mask = valid & (dates.dt.date == max_date)
        day_revenue = float(revenue[day_mask].sum())
        day_txns = int(day_mask.sum())

        return {
            "data_quality": "real",
            "date": str(max_date),
            "is_today": max_date == today,
            "revenue": day_revenue,
            "transaction_count": day_txns,
            "freshness_warning": sales_freshness_warning(df),
            "note": (
                None
                if max_date == today
                else (
                    f"Most recent recorded sales day is {max_date}, not today ({today}) — "
                    "the sales register may not yet carry today's entries."
                )
            ),
        }
    except Exception as exc:  # noqa: BLE001 — callers must never crash on this
        return {"status": "DATA_NOT_AVAILABLE", "error": str(exc)}

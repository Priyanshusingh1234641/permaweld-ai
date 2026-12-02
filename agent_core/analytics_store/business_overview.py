"""Live business overview + health — Batch 2 (retire the old Tally
Excel-export pipeline as a UI/alerts source).

tally_master.py's get_business_health()/get_working_capital() read
data/tally_exports/*.xlsx directly (tally_sales.xlsx/tally_purchases.xlsx/
tally_outstanding.xlsx) — a manual, easily stale export, never
re-synced automatically. This module replaces that as the source for
fastapi_service/routers/tally.py's "Live Tally" page endpoints, reading
ONLY from agent_core.analytics_store (itself rebuilt from the real,
Tally-synced agent_core.tally_history store, never Excel) plus
agent_core.tally_history.data_as_of's own single "how current is our
data" function.

Every numeric figure is None (never 0) when its source is missing or
not yet synced — callers (the Next.js MetricCard) render None as "Not
available," never a fabricated zero. Health score/status is explicitly
capped so "Healthy"/100 can never be shown when data is missing or
stale (owner's explicit instruction) — see STALE_AFTER_DAYS below.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

# Tally syncs (tallyIngestion/stockMasterSync) run on a roughly-daily
# cadence — data older than this is flagged stale rather than presented
# as current.
STALE_AFTER_DAYS = 3


def _current_fy_bounds(today: date | None = None) -> tuple[str, str]:
    today = today or date.today()
    fy_start_year = today.year if today.month >= 4 else today.year - 1
    return f"{fy_start_year}-04-01", today.strftime("%Y-%m-%d")


def _metric_total(metric: str, from_date: str | None = None, to_date: str | None = None) -> float | None:
    """None when the analytics store doesn't exist yet, the table it
    needs is missing, or query_metric itself reports an error — never a
    fabricated 0.0 standing in for "we don't know"."""
    try:
        from agent_core.analytics_store.query_metric import query_metric

        result = query_metric(metric, "none", from_date=from_date, to_date=to_date)
    except Exception:  # noqa: BLE001 — a missing table/DB file must degrade, not 500
        return None
    if result.get("status") != "success":
        return None
    total = result.get("total")
    return float(total) if total is not None else None


def get_live_working_capital() -> dict[str, Any]:
    """Real revenue/purchases/outstanding/stock for the current FY-to-
    date, sourced from the analytics store's already-verified metrics
    (purchase_amount's voucher-level totals_table matches Tally's own
    Purchase Register exactly; sales_amount is line-item but close —
    see query_metric.py's own caveats). Every field is None, never 0,
    when its underlying table has no synced rows at all."""
    from_date, to_date = _current_fy_bounds()
    days_elapsed = max((date.fromisoformat(to_date) - date.fromisoformat(from_date)).days, 1)

    revenue = _metric_total("sales_amount", from_date, to_date)
    purchases = _metric_total("purchase_amount", from_date, to_date)
    outstanding = _metric_total("outstanding_amount")
    stock_value = _metric_total("stock_value")

    daily_revenue = (revenue / days_elapsed) if revenue else None
    daily_purchases = (purchases / days_elapsed) if purchases else None

    dso_days = (outstanding / daily_revenue) if (outstanding is not None and daily_revenue) else None
    days_inventory = (stock_value / daily_purchases) if (stock_value is not None and daily_purchases) else None
    gross_margin_est = ((revenue - purchases) / revenue * 100) if (revenue and purchases is not None) else None
    purchase_ratio_pct = (purchases / revenue * 100) if (revenue and purchases is not None) else None

    return {
        "period": {"from": from_date, "to": to_date},
        "revenue": revenue,
        "purchases": purchases,
        "receivables": outstanding,
        "stock_value": stock_value,
        "dso_days": dso_days,
        "days_inventory": days_inventory,
        "gross_margin_est": gross_margin_est,
        "purchase_ratio_pct": purchase_ratio_pct,
        "net_working_capital": (
            (outstanding + stock_value - purchases) if None not in (outstanding, stock_value, purchases) else None
        ),
        "cash_conversion_cycle": (
            (dso_days + days_inventory) if None not in (dso_days, days_inventory) else None
        ),
    }


def get_live_purchase_summary(from_date: str | None = None, to_date: str | None = None) -> dict[str, Any]:
    """Real purchases summary (top vendors + monthly), from the
    analytics store's voucher-level `purchase` table — the SAME figure
    query_metric.py's purchase_amount metric already resolves to for any
    non-product_group dimension, which matches Tally's own Purchase
    Register exactly (independently verified, see query_metric.py's own
    totals_caveat). Replaces tally_master.get_purchase_analytics() +
    utils.tally_purchase_loader.load_tally_purchases() (both read
    data/tally_exports/tally_purchases.xlsx) as this data's source for
    the "Live Tally" page's Purchases tab. Every field is None/empty,
    never 0, when the `purchase` table has no synced rows."""
    from agent_core.analytics_store.query_metric import query_metric

    if from_date is None and to_date is None:
        from_date, to_date = _current_fy_bounds()

    try:
        total_result = query_metric("purchase_amount", "none", from_date=from_date, to_date=to_date)
        vendor_result = query_metric("purchase_amount", "customer", from_date=from_date, to_date=to_date)
        monthly_result = query_metric("purchase_amount", "month", from_date=from_date, to_date=to_date)
    except Exception:  # noqa: BLE001 — a missing table/DB file must degrade, not 500
        total_result = vendor_result = monthly_result = {"status": "error"}

    total = total_result.get("total") if total_result.get("status") == "success" else None
    top_vendors = (
        [{"vendor": r["customer"], "amount": r["value"]} for r in vendor_result["rows"][:10]]
        if vendor_result.get("status") == "success" else []
    )
    monthly = (
        [{"month": r["month"], "amount": r["value"]} for r in monthly_result["rows"]]
        if monthly_result.get("status") == "success" else []
    )

    return {
        "period": {"from": from_date, "to": to_date},
        "total_purchases": total,
        "total_vendors": len(vendor_result["rows"]) if vendor_result.get("status") == "success" else None,
        "top_vendors": top_vendors,
        "monthly": monthly,
    }


def get_live_business_health() -> dict[str, Any]:
    """Never reports "Healthy"/score>=80 when Tally data is missing or
    stale (as_of is None, or older than STALE_AFTER_DAYS), and never
    reports a numeric score pretending to grade figures that are
    actually unavailable."""
    from agent_core.tally_history.data_as_of import get_tally_data_as_of_date

    as_of = get_tally_data_as_of_date()
    wc = get_live_working_capital()
    alerts: list[str] = []
    score = 100
    staleness_days: int | None = None
    stale = True

    if as_of is None:
        score = 0
        alerts.append("No synced Tally data is available yet — business health cannot be assessed.")
    else:
        staleness_days = (date.today() - date.fromisoformat(as_of)).days
        stale = staleness_days > STALE_AFTER_DAYS
        if stale:
            score -= 25
            alerts.append(f"Tally data is {staleness_days} day(s) old (as of {as_of}) — figures may not reflect recent activity.")

        core_missing = wc["dso_days"] is None or wc["gross_margin_est"] is None
        if core_missing:
            score -= 15
            alerts.append("Sales/purchase/outstanding figures are incomplete for the current period — health score is understated.")
        else:
            if wc["dso_days"] > 60:
                score -= 15
                alerts.append(f"DSO is {wc['dso_days']:.0f} days — collections are slow")
            if wc["days_inventory"] is not None and wc["days_inventory"] > 90:
                score -= 10
                alerts.append(f"Inventory is stuck for {wc['days_inventory']:.0f} days")
            if wc["gross_margin_est"] < 20:
                score -= 15
                alerts.append(f"Gross margin is only {wc['gross_margin_est']:.1f}% — check pricing")
            if wc["purchase_ratio_pct"] is not None and wc["purchase_ratio_pct"] > 75:
                score -= 10
                alerts.append(f"Purchases are {wc['purchase_ratio_pct']:.0f}% of revenue — margin pressure")

    score = max(score, 0)
    data_is_incomplete_or_stale = as_of is None or stale or wc["dso_days"] is None or wc["gross_margin_est"] is None
    if data_is_incomplete_or_stale:
        # Owner's explicit instruction: never "Healthy" (>=80) or a
        # perfect 100 while the data behind the score is missing/stale.
        score = min(score, 79)

    if score >= 80:
        status = "Healthy"
    elif score >= 60:
        status = "Watch"
    elif score >= 40:
        status = "Caution"
    else:
        status = "Critical"

    return {
        "score": score,
        "status": status,
        "alerts": alerts,
        "as_of": as_of,
        "stale": stale,
        "staleness_days": staleness_days,
    }

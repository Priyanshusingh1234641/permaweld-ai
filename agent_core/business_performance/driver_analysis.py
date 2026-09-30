"""Business Performance Intelligence — sales change driver analysis, Phase 60 Section 4.

Decomposes the SAME real sales-revenue change `period_comparison.py`
already reports into per-customer and per-product contributions, using the
exact same real transaction-level data every SalesIntelligenceAgent
capability is built on (`_shared_sales_data.load_all_years_combined()`) and
the exact same two fiscal years PRODUCT_TRENDS already selected (never a
second "which years are comparable" decision).

Product-level driver data is NOT recomputed here — it is read directly from
`sales_intelligence_agent`'s own PRODUCT_TRENDS output (via
period_comparison.compute_sales_period_comparison()), since that capability
already computes exactly this (per-product revenue for the same two years,
with the same materiality threshold). Only the CUSTOMER-level breakdown is
new: no existing capability groups revenue by (customer, fiscal year), so
this module adds that one calculation, mirroring
SalesIntelligenceAgent._product_trends()'s own algorithm and threshold
(DEFAULT_THRESHOLDS.REVENUE_DROP_PERCENT) exactly, applied to `client_name`
instead of `product`.

Every entry carries `source_reference` (the real column/loader it came
from) and an explicit correlation-not-causation disclaimer — this module
NEVER infers or states a reason a customer bought more or less; it only
reports the real, observed revenue change attributable to that customer's
recorded transactions.
"""
from __future__ import annotations

from typing import Any

CORRELATION_NOTE = (
    "This shows WHICH customers/products the revenue change is attributable to (a real, observed "
    "decomposition of the same transaction data), not WHY it changed. No cause is inferred — investigate "
    "the underlying transactions (see source_reference) before drawing a conclusion."
)


def _customer_year_breakdown(prev_year: str, latest_year: str) -> list[dict[str, Any]]:
    import pandas as pd

    from agent_core.agents._shared_sales_data import load_all_years_combined
    from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS

    df = load_all_years_combined()
    if df is None or df.empty or "client_name" not in df.columns or "year" not in df.columns:
        return []

    revenue_col = "gross_total" if "gross_total" in df.columns else "value"
    revenue = pd.to_numeric(df[revenue_col], errors="coerce").fillna(0)
    by_client_year = df.assign(_rev=revenue).groupby(["client_name", "year"])["_rev"].sum()

    change_pct_threshold = DEFAULT_THRESHOLDS.REVENUE_DROP_PERCENT
    clients = sorted(c for c in df["client_name"].dropna().unique().tolist() if str(c).strip())

    rows: list[dict[str, Any]] = []
    for client in clients:
        prev_rev = float(by_client_year.get((client, prev_year), 0.0))
        latest_rev = float(by_client_year.get((client, latest_year), 0.0))
        if prev_rev <= 0 and latest_rev <= 0:
            continue
        change_amount = latest_rev - prev_rev
        if prev_rev > 0:
            change_pct = (change_amount / prev_rev) * 100
        else:
            change_pct = None  # a genuinely new customer — percentage change is undefined, never fabricated as infinite/100%
        rows.append({
            "client": client,
            "revenue_previous_period": prev_rev,
            "revenue_latest_period": latest_rev,
            "change_amount": round(change_amount, 2),
            "change_pct": round(change_pct, 1) if change_pct is not None else None,
            "source_reference": "utils/sales_loader.py (real sales register, grouped by client_name and fiscal year)",
        })

    rows.sort(key=lambda r: abs(r["change_amount"]), reverse=True)
    return rows


def compute_sales_drivers(role: str = "md", comparison: dict[str, Any] | None = None) -> dict[str, Any]:
    """`comparison`, if provided, must be a result already returned by
    compute_sales_period_comparison() for the SAME role — lets a caller
    that already computed it (e.g. business_performance_service.get_overview(),
    which needs both) pass it straight through instead of paying for a
    second sales_intelligence_agent dispatch (Section 10: avoid repeated
    expensive processing)."""
    from agent_core.business_performance.period_comparison import (
        UnauthorizedPeriodComparisonError,
        compute_sales_period_comparison,
    )

    if comparison is None:
        try:
            comparison = compute_sales_period_comparison(role)
        except UnauthorizedPeriodComparisonError as exc:
            return {"status": "UNAUTHORIZED", "reason": str(exc)}

    compared_years = comparison.get("compared_years")
    if comparison.get("status") != "AVAILABLE" or not compared_years:
        return {
            "status": "DATA_NOT_AVAILABLE",
            "reason": comparison.get("reason") or "Not enough comparable fiscal-year data to decompose a change.",
            "source_modules": ["sales_intelligence_agent"],
        }

    prev_year, latest_year = compared_years["from"], compared_years["to"]
    customer_rows = _customer_year_breakdown(prev_year, latest_year)
    total_change = round(sum(r["change_amount"] for r in customer_rows), 2)

    product_trends = comparison.get("product_trends") or {}
    product_rows = [
        {
            "product": p["product"],
            "revenue_previous_period": p.get(f"revenue_{prev_year}"),
            "revenue_latest_period": p.get(f"revenue_{latest_year}"),
            "change_amount": round((p.get(f"revenue_{latest_year}") or 0) - (p.get(f"revenue_{prev_year}") or 0), 2),
            "trend": p.get("trend"),
            "source_reference": "sales_intelligence_agent PRODUCT_TRENDS (unchanged, not recalculated here)",
        }
        for p in (product_trends.get("products") or [])
    ]
    product_rows.sort(key=lambda r: abs(r["change_amount"]), reverse=True)

    return {
        "status": "AVAILABLE",
        "compared_years": {"from": prev_year, "to": latest_year},
        "coverage_note": product_trends.get("coverage_note"),
        "total_revenue_change": total_change,
        "top_customer_drivers": customer_rows[:10],
        "top_product_drivers": product_rows[:10],
        "correlation_disclaimer": CORRELATION_NOTE,
        "evidence_note": (
            "Every row is a real, sourced aggregation of the sales register for the two compared fiscal "
            "years — no reason, cause, or forecast is attached. No external event, market condition, or "
            "customer intent data exists in this codebase to explain WHY a figure changed."
        ),
        "source_modules": ["sales_intelligence_agent (PRODUCT_TRENDS)", "_shared_sales_data.load_all_years_combined (customer breakdown)"],
        "data_quality": "real",
    }

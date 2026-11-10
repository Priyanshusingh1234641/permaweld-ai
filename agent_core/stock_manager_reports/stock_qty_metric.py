"""Serves the Data Analyst AI's (JARVIS) "stock_qty" metric from the
stock manager's latest Excel report — MASTER TASK v3, Stock Manager
Excel ingestion STEP 2's own "stock qty everywhere ... JARVIS ... =
latest Excel report" rule. agent_core.analytics_store.query_metric's
own stock_qty _MetricDef reads Tally's stock_item_current directly,
which this whole initiative's owner decision says drifts from the
real physical count. This module intercepts ONLY the "stock_qty"
metric at the LLM tool boundary (agent_core/llm/tools.py's
tool_query_metric()), matching query_metric()'s own response shape
exactly — query_metric() itself is never touched, and every other
metric it serves (sales/purchase/outstanding/etc.) is completely
unaffected.

Only handles the two dimensions that are actually meaningful for a
point-in-time stock snapshot with no date column — "none" (a single
mixed-unit total, same honest caveat Tally's own stock_qty metric
already carries) and "product_group" (a real, meaningful breakdown,
matching get_stock_summary()'s own category breakdown). Any other
dimension, a filter, or a date/fiscal-year range (stock qty has no
date column to filter by) falls through to the generic Tally-sourced
query_metric() path unchanged — never silently misinterpreted here.
"""
from __future__ import annotations

from typing import Any

STOCK_QTY_CAVEAT = (
    "Physical quantity from the stock manager's latest daily Excel report "
    "(not Tally's stock_item_current — the owner's own decision is that "
    "report is authoritative for current stock quantity; Tally stays "
    "authoritative for stock VALUE). Mixing products with different units "
    "(KGS/TUBE/No's/...) under one total is not meaningful — always break "
    "this down by product_group."
)


def stock_qty_from_latest_report(dimension: str, filters: dict[str, str] | None) -> dict[str, Any] | None:
    """Returns None (never an error) when no stock manager report has
    ever been received, OR when this dimension/filter combination isn't
    one of the two this module actually serves — the caller
    (tool_query_metric()) falls through to the generic Tally-sourced
    query_metric() path in either case, exactly as it would have before
    this module existed."""
    if dimension not in ("none", "product_group"):
        return None
    if filters:
        # A product_group FILTER narrows a line-item table query_metric()
        # already handles correctly for every other metric — not
        # re-implemented here; falls through to that path.
        return None

    from agent_core.stock_manager_reports.store import get_stock_report_store

    report = get_stock_report_store().get_latest_report()
    if report is None:
        return None

    physical_items = [i for i in report.get("items", []) if not i.get("is_service_item")]

    if dimension == "none":
        total = sum(float(i.get("current_qty") or 0.0) for i in physical_items)
        rows: list[dict[str, Any]] = [{"total": total}]
    else:
        totals: dict[str, float] = {}
        for item in physical_items:
            group = item.get("business_unit") or "Unclassified"
            totals[group] = totals.get(group, 0.0) + float(item.get("current_qty") or 0.0)
        rows = [{"product_group": g, "value": v} for g, v in sorted(totals.items(), key=lambda kv: kv[1], reverse=True)]
        total = sum(totals.values())

    return {
        "status": "success",
        "metric": "stock_qty",
        "dimension": dimension,
        "rows": rows,
        "total": total,
        "period": {"from_date": None, "to_date": None, "fiscal_year": None},
        "is_partial_period": False,
        "data_as_of": report.get("report_date"),
        "data_as_of_basis": "stock_manager_report",
        "caveat": STOCK_QTY_CAVEAT,
    }

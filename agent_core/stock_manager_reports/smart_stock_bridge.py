"""Re-runs Smart Stock Calculator (agent_core.stock_intelligence.
smart_stock_calculator) on the stock manager's latest Excel report
instead of Tally's stock_item_current — MASTER TASK v3, Stock Manager
Excel ingestion STEP 2's own explicit ask: "the earlier 140 CRITICAL
looked wrong" needs re-checking against the now-authoritative current-
stock source, with the report's own self-declared date as "as of"
(never today's wall-clock date, for the SAME reason
build_smart_stock_plan()'s own docstring already gives for Tally's
data-as-of date: the sales-history window must line up with when the
stock figure was actually true, not with "now").

Reuses compute_item_stock_plan() and summarize_buckets() exactly as
written — only the CURRENT-STOCK figures themselves and the as_of
date change source. Sales history (the demand signal used to compute
days-of-cover) stays real Tally sales_detail data throughout; this
module never invents a parallel sales history.
"""
from __future__ import annotations

from datetime import date as _date
from typing import Any

from agent_core.stock_intelligence.smart_stock_calculator import (
    DATA_NOT_AVAILABLE,
    DEFAULT_LEAD_TIME_DAYS,
    compute_item_stock_plan,
    load_lead_time_overrides,
    summarize_buckets,
)


def build_smart_stock_plan_from_report(
    report: dict[str, Any],
    sales_detail_rows: list[dict[str, Any]],
    lead_time_overrides: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Pure function. `report` is exactly a StockReportStore record's own
    shape (report_date + items, each already carrying tally_item_name/
    current_qty/is_service_item from ingestion.py's own classification —
    never re-derived here). Service items are excluded the SAME way the
    Tally-sourced plan already excludes them — this is the one existing
    classifier, not a second physical/service decision."""
    report_date = report.get("report_date")
    as_of = _date.fromisoformat(report_date) if report_date else None
    if as_of is None:
        return {"status": DATA_NOT_AVAILABLE, "reason": "stock report has no report_date", "items": []}

    overrides = lead_time_overrides or {}
    physical_items = [i for i in report.get("items", []) if not i.get("is_service_item")]
    excluded_service_count = len(report.get("items", [])) - len(physical_items)

    rows_by_item: dict[str, list[dict[str, Any]]] = {}
    for row in sales_detail_rows:
        rows_by_item.setdefault(row.get("stock_item_name"), []).append(row)

    plans: list[dict[str, Any]] = []
    unmatched_items: list[dict[str, Any]] = []
    for item in physical_items:
        # An item this report couldn't resolve to a real Tally name has no
        # key to look up real sales history against — reported separately,
        # never silently assigned a fabricated "no sales ever" history
        # under its raw Excel label.
        tally_name = item.get("tally_item_name")
        if tally_name is None:
            unmatched_items.append(item)
            continue
        lead_time_days = overrides.get(tally_name, DEFAULT_LEAD_TIME_DAYS)
        plan = compute_item_stock_plan(
            item_name=tally_name,
            current_stock=item.get("current_qty", 0.0),
            sales_detail_rows_for_item=rows_by_item.get(tally_name, []),
            as_of_date=as_of,
            lead_time_days=lead_time_days,
            lead_time_is_default=tally_name not in overrides,
        )
        plans.append(plan)

    return {
        "status": "OK",
        "data_as_of": report_date,
        "source": "stock_manager_report",
        "service_item_count_excluded": excluded_service_count,
        "unmatched_item_count": len(unmatched_items),
        "unmatched_items": [{"excel_label": i.get("excel_label"), "current_qty": i.get("current_qty")} for i in unmatched_items],
        "items": plans,
        "bucket_counts": summarize_buckets(plans),
    }


def build_smart_stock_plan_from_latest_report(override_path: str | None = None) -> dict[str, Any]:
    """Real-store-backed convenience wrapper, matching
    build_smart_stock_plan_from_store()'s own precedent."""
    from agent_core.analytics_store.loaders import load_sales_detail_lines
    from agent_core.stock_manager_reports.store import get_stock_report_store

    report = get_stock_report_store().get_latest_report()
    if report is None:
        return {"status": DATA_NOT_AVAILABLE, "reason": "no stock manager report has ever been received", "items": []}

    sales_rows, _ = load_sales_detail_lines()
    overrides = load_lead_time_overrides(override_path)
    return build_smart_stock_plan_from_report(report, sales_rows, overrides)


def get_production_smart_stock_plan(override_path: str | None = None) -> dict[str, Any]:
    """The one function every real caller (the Smart Stock API, the
    alert notifier) should use — MASTER TASK v3, Stock Manager Excel
    ingestion STEP 2's "stock qty everywhere = latest Excel report" rule.
    Uses the stock manager's latest Excel report whenever one has EVER
    been received, however old (the freshness badge communicates
    staleness — this function never silently swaps back to Tally just
    because today's report hasn't arrived yet, per the task's own "never
    silently fall back to stale data" rule). Falls back to the
    Tally-sourced plan ONLY for the bootstrapping period before any
    report has ever been ingested at all — clearly flagged via `source`,
    never a silent substitution."""
    from agent_core.stock_intelligence.smart_stock_calculator import build_smart_stock_plan_from_store
    from agent_core.stock_manager_reports.freshness import compute_freshness, no_report_freshness
    from agent_core.stock_manager_reports.store import get_stock_report_store

    report = get_stock_report_store().get_latest_report()
    if report is None:
        plan = build_smart_stock_plan_from_store(override_path)
        plan["source"] = "tally_stock_item_current"
        plan["source_note"] = "No stock manager report has ever been received — falling back to Tally's stock_item_current."
        plan["freshness"] = no_report_freshness()
        return plan

    plan = build_smart_stock_plan_from_latest_report(override_path)
    from datetime import date as _date

    plan["freshness"] = compute_freshness(_date.fromisoformat(report["report_date"]), report.get("ingested_at"))
    return plan

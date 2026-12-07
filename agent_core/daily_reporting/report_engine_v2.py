"""Daily Business Report — redesigned content, built alongside (not
instead of) report_engine.py's existing compute_daily_report().

Why a separate module rather than editing report_engine.py in place:
compute_daily_report()'s existing output shape (opening/closing/implied
figures, a flat units-based stock total) is still read by the on-screen
Daily Report page (next-app) and its own tests — out of scope for this
change, which the owner scoped explicitly to "The Daily Business Report
(PDF + email)". This module computes a second, additive content block
(assembled by compute_report_v2() below) that the PDF and the email
switch to reading EXCLUSIVELY; daily_report_service.py merges it onto
the existing report dict under a new "v2" key so both consumers keep
working against the same persisted record.

Every figure here traces to a real source already established elsewhere
in this app — this module composes and formats, it does not invent a
second calculation path for anything that already has one:

  - Sales/receipts/top customers/top products: the real Tally voucher
    entities (agent_core.tally_history.store — "sales"/"receipt"/
    "sales_detail"), the SAME entity records
    agent_core.tally_intelligence.analytics.py's top_customers_by_tally_
    sales() and this app's whole TALLY_ONLY_MODE already treat as
    authoritative.
  - Outstanding total: smart_accounts.calculate_outstanding_analysis()
    (Tally's own Balance Sheet Sundry Debtors) — the SAME single
    function report_engine.py's own closing_total already uses.
  - Ageing/overdue: utils.outstanding_loader.load_outstanding() (Tally
    Bills Receivable bill-wise rollup) — same source report_engine.py
    already uses for its own bill-wise detail.
  - Stock value + negative stock: agent_core.tally_history.stock_
    summary.build_stock_summary_from_store() (Tally Stock Summary,
    stock_item_current/master — the full 279-item physical catalog).
  - Critical/watch/out-of-stock + days of cover + reorder qty:
    agent_core.stock_intelligence.smart_stock_calculator.
    build_smart_stock_plan_from_store() ("Smart Stock") — already
    excludes service items on its own.
  - Dispatch: agent_core.stock_manager_reports.dispatch_store (the
    stock manager's own daily upload) — NOT utils.stock_loader.
    get_dispatch_df() (a permanently-empty legacy Excel path; see the
    2026-11-25 investigation that found this).
  - Tenders: agent_core.tender_parser.deadline_reminders.
    check_upcoming_tender_deadlines() + agent_core.gem_tender_extension.
    tender_lead_store.
  - Approvals/quotations: agent_core.approval.approval_engine +
    agent_core.quotation_followup (quotation_source + quotation_status_
    store).

Every period figure sourced from Tally (sales/receipts/customers/
products/outstanding/ageing) is anchored to the REAL calendar (today,
this calendar month, this Indian financial year) rather than silently
rebased to wherever Tally's sync happens to currently stop — when the
real Tally data-as-of date falls before a period's start, that period
is honestly NOT_AVAILABLE, never a fabricated zero (owner's own
instruction, Section B.2). Stock and dispatch are anchored to their own
real, independent as-of dates (the stock master-data sync's last run,
the stock manager's own latest uploaded dispatch day) since neither
depends on the Tally voucher sync.
"""
from __future__ import annotations

from datetime import date as date_cls
from datetime import timedelta
from typing import Any

NOT_AVAILABLE = "NOT_AVAILABLE"


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        f = float(value)
        return f if f == f else default
    except (TypeError, ValueError):
        return default


def _parse_iso(value: str | None) -> date_cls | None:
    if not value:
        return None
    try:
        return date_cls.fromisoformat(str(value)[:10])
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Period helpers — real calendar, Indian financial year (Apr 1 - Mar 31)
# ---------------------------------------------------------------------------


def _fy_start(d: date_cls) -> date_cls:
    return date_cls(d.year, 4, 1) if d.month >= 4 else date_cls(d.year - 1, 4, 1)


def _shift_one_year_back(d: date_cls) -> date_cls:
    try:
        return d.replace(year=d.year - 1)
    except ValueError:  # Feb 29 with no leap year a year earlier
        return d.replace(year=d.year - 1, day=d.day - 1)


def _sum_amount_in_range(rows: list[dict[str, Any]], start: date_cls, end: date_cls) -> tuple[float, int]:
    total = 0.0
    count = 0
    for row in rows:
        d = _parse_iso(row.get("date"))
        if d is None or d < start or d > end:
            continue
        total += _safe_float(row.get("amount"))
        count += 1
    return round(total, 2), count


def _max_record_date(rows: list[dict[str, Any]]) -> date_cls | None:
    """The real latest date THIS SPECIFIC set of rows actually has — never
    the cross-entity get_tally_data_as_of_date(), which is a MAX across
    several voucher types and can be newer than any one entity's own
    latest real record (confirmed live: the overall as-of is driven by
    `receipt`, while `sales` itself stops 4 days earlier — using the
    shared date here would silently claim `sales` coverage it doesn't
    have, and WOULD produce exactly the fabricated-zero bug this module
    exists to fix)."""
    latest: date_cls | None = None
    for row in rows:
        d = _parse_iso(row.get("date"))
        if d is not None and (latest is None or d > latest):
            latest = d
    return latest


def _period_figure(rows: list[dict[str, Any]], start: date_cls, end: date_cls, entity_as_of: date_cls | None, display_as_of: str | None) -> dict[str, Any]:
    """A real-calendar-anchored sum, honestly NOT_AVAILABLE when THIS
    entity's own real data is behind the entire period — never a
    fabricated zero for a period that simply hasn't synced yet.
    `entity_as_of` (this entity's own latest real record) decides
    availability; `display_as_of` (the single shared Tally-wide as-of
    date) is only what's shown to the reader, matching the one-date
    "Tally data up to <date>" phrasing used everywhere else in this
    report."""
    if entity_as_of is None or entity_as_of < start:
        return {"total": NOT_AVAILABLE, "count": 0, "data_as_of": display_as_of}
    total, count = _sum_amount_in_range(rows, start, end)
    return {"total": total, "count": count, "data_as_of": display_as_of}


def compute_sales_section(report_date: date_cls) -> dict[str, Any]:
    from agent_core.tally_history.data_as_of import get_tally_data_as_of_date
    from agent_core.tally_history.store import get_tally_historical_store

    store = get_tally_historical_store()
    # store.list_all() returns each record wrapped as {data: {...}, ...} —
    # unwrap to the real voucher fields once here, not at every call site.
    sales_rows = [r["data"] for r in store.list_all("sales")]
    as_of_str = get_tally_data_as_of_date()
    sales_as_of = _max_record_date(sales_rows)

    yesterday = report_date - timedelta(days=1)
    yesterday_fig = _period_figure(sales_rows, yesterday, yesterday, sales_as_of, as_of_str)

    month_start = report_date.replace(day=1)
    mtd_fig = _period_figure(sales_rows, month_start, report_date, sales_as_of, as_of_str)
    last_month_end = month_start - timedelta(days=1)
    last_month_same_days_start = last_month_end.replace(day=1)
    last_month_same_days_end = min(last_month_end, last_month_same_days_start + timedelta(days=report_date.day - 1))
    last_month_fig = _period_figure(sales_rows, last_month_same_days_start, last_month_same_days_end, sales_as_of, as_of_str)

    fy_start = _fy_start(report_date)
    fy_fig = _period_figure(sales_rows, fy_start, report_date, sales_as_of, as_of_str)
    last_fy_start = _shift_one_year_back(fy_start)
    last_fy_end = _shift_one_year_back(report_date)
    last_fy_fig = _period_figure(sales_rows, last_fy_start, last_fy_end, sales_as_of, as_of_str)

    from agent_core.analytics_store.loaders import load_sales_detail_lines

    detail_rows, _ = load_sales_detail_lines()
    detail_as_of = _max_record_date(detail_rows)

    top_customers: list[dict[str, Any]] = []
    if sales_as_of is not None and sales_as_of >= month_start:
        totals: dict[str, float] = {}
        for row in sales_rows:
            d = _parse_iso(row.get("date"))
            if d is None or d < month_start or d > report_date:
                continue
            party = row.get("party") or "Unknown"
            totals[party] = totals.get(party, 0.0) + _safe_float(row.get("amount"))
        top_customers = [
            {"name": name, "amount": round(amount, 2)}
            for name, amount in sorted(totals.items(), key=lambda kv: -kv[1])[:5]
        ]

    top_products: list[dict[str, Any]] = []
    if detail_as_of is not None and detail_as_of >= month_start:
        prod_totals: dict[str, float] = {}
        for row in detail_rows:
            d = _parse_iso(row.get("date"))
            if d is None or d < month_start or d > report_date:
                continue
            item = row.get("stock_item_name") or "Unknown item"
            prod_totals[item] = prod_totals.get(item, 0.0) + _safe_float(row.get("amount"))
        top_products = [
            {"name": name, "amount": round(amount, 2)}
            for name, amount in sorted(prod_totals.items(), key=lambda kv: -kv[1])[:5]
        ]

    return {
        "yesterday": yesterday_fig,
        "month_to_date": mtd_fig,
        "same_days_last_month": last_month_fig,
        "fy_to_date": fy_fig,
        "last_fy_same_period": last_fy_fig,
        "top_customers": top_customers,
        "top_products": top_products,
        "data_as_of": as_of_str,
    }


# ---------------------------------------------------------------------------
# Outstanding + Collections
# ---------------------------------------------------------------------------


def compute_outstanding_total(report_date: date_cls) -> dict[str, Any]:
    from agent_core.tally_history.data_as_of import get_tally_data_as_of_date

    as_of = get_tally_data_as_of_date()
    try:
        from smart_accounts import calculate_outstanding_analysis

        canonical = calculate_outstanding_analysis()
        total = canonical.get("total_outstanding")
        if total is None:
            return {"total": NOT_AVAILABLE, "data_as_of": as_of, "exception": "Tally's Balance Sheet Sundry Debtors total is not available."}
        recon = canonical.get("reconciliation") or {}
        return {
            "total": round(_safe_float(total), 2),
            "data_as_of": as_of,
            "source": canonical.get("source"),
            # Added 2026-12-07 — the headline is one of two Tally
            # figures that disagree, so the daily report carries
            # the reconciling line beside it rather than a bare
            # number (owner instruction).
            "headline_source_label": (canonical.get("headline_source") or {}).get("label"),
            "reconciling_line": recon.get("reconciling_line"),
            "bill_wise_total": canonical.get("bill_wise_total"),
        }
    except Exception as exc:  # noqa: BLE001
        return {"total": NOT_AVAILABLE, "data_as_of": as_of, "exception": f"Could not be computed ({exc})."}


_OVERDUE_BUCKETS = (
    ("days_90_180", "90-180 days"), ("days_180_360", "180-360 days"), ("days_360_plus", "360+ days"),
)
_ALL_AGING_BUCKETS = (
    ("days_0_30", "0-30 days"), ("days_30_60", "30-60 days"), ("days_60_90", "60-90 days"),
) + _OVERDUE_BUCKETS


def compute_ageing_and_overdue(report_date: date_cls) -> dict[str, Any]:
    from agent_core.tally_history.data_as_of import get_tally_data_as_of_date

    as_of = get_tally_data_as_of_date()
    try:
        from utils.outstanding_loader import load_outstanding

        df = load_outstanding().get("sheet1")
    except Exception as exc:  # noqa: BLE001
        return {"aging": {}, "overdue_total_90_plus": NOT_AVAILABLE, "top_overdue_customers": [], "data_as_of": as_of, "exception": f"Bill-wise outstanding detail could not be loaded ({exc})."}

    import pandas as pd

    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return {"aging": {}, "overdue_total_90_plus": NOT_AVAILABLE, "top_overdue_customers": [], "data_as_of": as_of, "exception": "Bill-wise outstanding register returned no rows."}

    aging: dict[str, float] = {}
    for col, label in _ALL_AGING_BUCKETS:
        if col in df.columns:
            aging[label] = round(_safe_float(df[col].sum()), 2)

    overdue_cols = [c for c, _ in _OVERDUE_BUCKETS if c in df.columns]
    overdue_total = round(_safe_float(df[overdue_cols].sum().sum()), 2) if overdue_cols else NOT_AVAILABLE

    top_overdue: list[dict[str, Any]] = []
    if overdue_cols and "client_name" in df.columns:
        df = df.copy()
        df["_overdue_amount"] = df[overdue_cols].sum(axis=1)
        ranked = df[df["_overdue_amount"] > 0].sort_values("_overdue_amount", ascending=False).head(10)
        for _, row in ranked.iterrows():
            worst_bucket = next((label for col, label in reversed(_OVERDUE_BUCKETS) if col in df.columns and _safe_float(row.get(col)) > 0), "90+ days")
            top_overdue.append({
                "client_name": str(row["client_name"]),
                "overdue_amount": round(_safe_float(row["_overdue_amount"]), 2),
                "days_overdue_label": worst_bucket,
            })

    return {"aging": aging, "overdue_total_90_plus": overdue_total, "top_overdue_customers": top_overdue, "data_as_of": as_of}


def compute_collections_section(report_date: date_cls) -> dict[str, Any]:
    from agent_core.tally_history.data_as_of import get_tally_data_as_of_date
    from agent_core.tally_history.store import get_tally_historical_store

    store = get_tally_historical_store()
    receipt_rows = [r["data"] for r in store.list_all("receipt")]
    display_as_of = get_tally_data_as_of_date()
    receipt_as_of = _max_record_date(receipt_rows)

    window_start = report_date - timedelta(days=6)
    receipts_7d = _period_figure(receipt_rows, window_start, report_date, receipt_as_of, display_as_of)
    ageing = compute_ageing_and_overdue(report_date)

    return {"receipts_last_7_days": receipts_7d, **ageing}


# ---------------------------------------------------------------------------
# Stock
# ---------------------------------------------------------------------------


def compute_stock_section() -> dict[str, Any]:
    from agent_core.stock_intelligence.smart_stock_calculator import build_smart_stock_plan_from_store
    from agent_core.tally_history.store import get_tally_historical_store
    from agent_core.tally_history.stock_summary import build_stock_summary_from_store

    store = get_tally_historical_store()
    value_as_of = store.last_run_at_for("stock_item_current")
    try:
        summary = build_stock_summary_from_store()
        stock_value = round(_safe_float(summary["physical_total_value"]), 2)
        negative_stock = summary["negative_stock_items"]
    except Exception as exc:  # noqa: BLE001
        stock_value = NOT_AVAILABLE
        negative_stock = []
        summary = {"exception": str(exc)}

    plan = build_smart_stock_plan_from_store()
    if plan.get("status") != "OK":
        return {
            "stock_value": stock_value, "stock_value_as_of": value_as_of,
            "critical_count": NOT_AVAILABLE, "watch_count": NOT_AVAILABLE, "out_of_stock_count": NOT_AVAILABLE,
            "critical_items": [], "watch_items": [], "out_of_stock_items": [],
            "negative_stock": negative_stock, "smart_stock_as_of": None,
            "exception": plan.get("reason", "Smart Stock could not be computed."),
        }

    items = plan["items"]
    critical_items = [i for i in items if i["status"] == "CRITICAL"]
    watch_items = [i for i in items if i["status"] == "WATCH"]
    out_of_stock_items = [i for i in items if i["status"] == "OUT_OF_STOCK"]

    def _for_report(i: dict[str, Any]) -> dict[str, Any]:
        return {
            "product_name": i["product_name"],
            "current_stock": i["current_stock"],
            "days_of_cover": i["days_of_cover"],
            "reorder_qty": i["reorder_qty"],
        }

    return {
        "stock_value": stock_value,
        "stock_value_as_of": value_as_of,
        "critical_count": plan["bucket_counts"]["critical"],
        "watch_count": plan["bucket_counts"]["watch"],
        "out_of_stock_count": plan["out_of_stock_count"],
        "critical_items": [_for_report(i) for i in sorted(critical_items, key=lambda i: i["days_of_cover"] if i["days_of_cover"] is not None else 0)],
        "watch_items": [_for_report(i) for i in sorted(watch_items, key=lambda i: i["days_of_cover"] if i["days_of_cover"] is not None else 0)],
        "out_of_stock_items": [_for_report(i) for i in out_of_stock_items],
        "negative_stock": negative_stock,
        "smart_stock_as_of": plan.get("data_as_of"),
    }


# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------


def compute_dispatch_section() -> dict[str, Any]:
    from agent_core.stock_manager_reports.dispatch_store import get_dispatch_store

    rows = get_dispatch_store().list_all()
    if not rows:
        return {"as_of_date": None, "rows": [], "exception": "No dispatch data has been received from the stock manager yet."}

    latest_date = max(r["inv_date"] for r in rows if r.get("inv_date"))
    todays = [r for r in rows if r.get("inv_date") == latest_date]
    out_rows = []
    for r in todays:
        items_text = ", ".join(f"{li.get('product_text', '')} ({li.get('qty_text', '')})" for li in (r.get("line_items") or [])) or r.get("product_raw", "")
        out_rows.append({
            "customer": r.get("customer", ""),
            "place": r.get("destination", ""),
            "items": items_text,
            "qty": r.get("qty_raw", ""),
            "transporter": r.get("transporter") or NOT_AVAILABLE,
            "lr_no": r.get("lr_no") or NOT_AVAILABLE,
        })
    return {"as_of_date": latest_date, "rows": out_rows}


# ---------------------------------------------------------------------------
# Tenders
# ---------------------------------------------------------------------------


def compute_tenders_section(report_date: date_cls) -> dict[str, Any]:
    from agent_core.tender_parser.deadline_reminders import check_upcoming_tender_deadlines

    deadlines = check_upcoming_tender_deadlines(today=report_date, window_days=7)

    try:
        from agent_core.gem_tender_extension.tender_lead_store import get_gem_tender_lead_store

        leads = get_gem_tender_lead_store().list_all()
        new_leads = [l for l in leads if l.get("status") == "new"]
    except Exception:  # noqa: BLE001
        new_leads = []

    return {
        "deadlines_next_7_days": sorted(deadlines, key=lambda d: d.get("days_remaining", 999)),
        "new_gem_leads": new_leads,
    }


# ---------------------------------------------------------------------------
# Approvals + Quotations
# ---------------------------------------------------------------------------


def compute_approvals_and_quotations_section() -> dict[str, Any]:
    try:
        from agent_core.approval.approval_engine import ApprovalState, get_approval_engine

        pending = get_approval_engine().list(state=ApprovalState.PENDING)  # already sorted newest-first
        approvals_top5 = [
            {"recommended_action": r.context.recommended_action, "reason": r.context.reason, "risk_level": r.context.risk_level.value}
            for r in pending[:5]
        ]
        approvals_count = len(pending)
    except Exception:  # noqa: BLE001
        approvals_top5, approvals_count = [], NOT_AVAILABLE

    try:
        from agent_core.quotation_followup.quotation_source import load_quotations
        from agent_core.quotation_followup.quotation_status_store import PENDING, get_quotation_status_store

        quotes = load_quotations()
        statuses = {s.quote_no: s.status for s in get_quotation_status_store().list_all()}
        pending_quotes = [q for q in quotes if statuses.get(q["quote_no"], PENDING) == PENDING]
        pending_quotes_sorted = sorted(pending_quotes, key=lambda q: q.get("grand_total") or 0, reverse=True)
        quotations_top5 = [{"client": q.get("client", ""), "amount": q.get("grand_total")} for q in pending_quotes_sorted[:5]]
        quotations_count = len(pending_quotes)
    except Exception:  # noqa: BLE001
        quotations_top5, quotations_count = [], NOT_AVAILABLE

    return {
        "pending_approvals_count": approvals_count, "pending_approvals_top5": approvals_top5,
        "pending_quotations_count": quotations_count, "pending_quotations_top5": quotations_top5,
    }


# ---------------------------------------------------------------------------
# Headline tiles + today's 3 actions
# ---------------------------------------------------------------------------


def compute_headline(sales: dict[str, Any], outstanding: dict[str, Any], ageing: dict[str, Any], stock: dict[str, Any]) -> dict[str, Any]:
    return {
        "sales_month_to_date": sales["month_to_date"],
        "sales_same_days_last_month": sales["same_days_last_month"],
        "sales_fy_to_date": sales["fy_to_date"],
        "sales_last_fy_same_period": sales["last_fy_same_period"],
        "outstanding_total": outstanding["total"],
        "outstanding_data_as_of": outstanding["data_as_of"],
        "overdue_90_plus": ageing["overdue_total_90_plus"],
        "stock_value": stock["stock_value"],
        "stock_value_as_of": stock["stock_value_as_of"],
        "critical_stock_items": stock["critical_count"],
    }


def compute_todays_actions(ageing: dict[str, Any], stock: dict[str, Any], tenders: dict[str, Any]) -> list[dict[str, str]]:
    actions: list[dict[str, str]] = []

    top_overdue = ageing.get("top_overdue_customers") or []
    if top_overdue:
        c = top_overdue[0]
        actions.append({
            "action": f"Chase payment from {c['client_name']}",
            "why": f"Rs {c['overdue_amount']:,.0f} overdue, {c['days_overdue_label']}.",
        })

    runout_candidates = [i for i in (stock.get("out_of_stock_items") or []) + (stock.get("critical_items") or [])]
    if runout_candidates:
        item = runout_candidates[0]
        cover = item.get("days_of_cover")
        why = "Already out of stock." if cover == 0 else f"Only {cover:.1f} days of cover left."
        actions.append({"action": f"Reorder {item['product_name']}", "why": why})

    nearest_deadline = (tenders.get("deadlines_next_7_days") or [None])[0]
    if nearest_deadline:
        actions.append({
            "action": f"Tender deadline: {nearest_deadline.get('buyer', 'Unknown buyer')}",
            "why": f"{nearest_deadline.get('deadline_label', 'Deadline')} in {nearest_deadline.get('days_remaining')} day(s).",
        })

    return actions[:3]


# ---------------------------------------------------------------------------
# Data notes
# ---------------------------------------------------------------------------


def compute_data_notes(sales: dict[str, Any], stock: dict[str, Any], dispatch: dict[str, Any]) -> list[str]:
    notes: list[str] = []
    if sales.get("data_as_of"):
        notes.append(f"Sales and outstanding: Tally data up to {sales['data_as_of']}.")
    if stock.get("stock_value_as_of"):
        notes.append(f"Stock value: Tally stock data refreshed on {stock['stock_value_as_of'][:10]}.")
    if dispatch.get("as_of_date"):
        notes.append(f"Dispatch: stock manager's report of {dispatch['as_of_date']}.")
    elif dispatch.get("exception"):
        notes.append(f"Dispatch: {dispatch['exception']}")

    # Real bug fix, 2026-12-06 — a wrong (COMPANY_MISMATCH) or valid-but-
    # unexpected (NON_DEFAULT_COMPANY_OPEN) Tally company used to be
    # invisible outside the Data Accuracy page; this report must never
    # imply today's figures are current without surfacing that. Reuses
    # the SAME read-only check health_monitor.py's check_tally_company()
    # and data_accuracy.service's own finding already rely on — never a
    # second way to ask Tally who it is. TALLY_UNAVAILABLE is deliberately
    # NOT noted here (same established convention as ingestion.py's own
    # handling): Tally being closed outside office hours is routine, not
    # a reason to caveat every single report. Never raises — a failed
    # check here must never break report generation.
    try:
        from agent_core.data_accuracy.service import check_tally_connection

        tally_check = check_tally_connection()
        if tally_check.get("status") in ("COMPANY_MISMATCH", "NON_DEFAULT_COMPANY_OPEN"):
            notes.append(tally_check.get("message") or f"Tally: {tally_check['status']}")
    except Exception:  # noqa: BLE001
        pass

    return notes


# ---------------------------------------------------------------------------
# Top-level assembly
# ---------------------------------------------------------------------------


def compute_report_v2(report_date: date_cls) -> dict[str, Any]:
    sales = compute_sales_section(report_date)
    outstanding = compute_outstanding_total(report_date)
    collections = compute_collections_section(report_date)
    stock = compute_stock_section()
    dispatch = compute_dispatch_section()
    tenders = compute_tenders_section(report_date)
    approvals_quotations = compute_approvals_and_quotations_section()

    headline = compute_headline(sales, outstanding, collections, stock)
    actions = compute_todays_actions(collections, stock, tenders)
    data_notes = compute_data_notes(sales, stock, dispatch)

    return {
        "report_date": report_date.isoformat(),
        "headline": headline,
        "todays_actions": actions,
        "sales": sales,
        "collections": collections,
        "stock": stock,
        "dispatch": dispatch,
        "tenders": tenders,
        "approvals_and_quotations": approvals_quotations,
        "data_notes": data_notes,
    }

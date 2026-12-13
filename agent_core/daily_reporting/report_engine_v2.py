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


def _inr_text(value: Any, decimals: int = 0) -> str:
    """Indian lakh/crore grouping for a figure this module bakes into a
    SENTENCE.

    Real bug fix, 2026-12-13: pdf_report._inr() already groups every
    figure the PDF lays out itself, but the two strings composed HERE —
    today's actions and the outstanding reconcile lines — went out with
    plain Western grouping ("Rs 444,208", "Rs 12,105,264.51") beside
    correctly grouped tiles in the very same report. Same shared helper
    (agent_core.llm.system_prompt.apply_indian_number_grouping) every
    other money-formatting site in this app already uses — never a
    second grouping implementation.
    """
    from agent_core.llm.system_prompt import apply_indian_number_grouping

    try:
        return apply_indian_number_grouping(f"Rs {float(value):,.{decimals}f}")
    except (TypeError, ValueError):
        return "Not available"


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
    # REAL BUG FIX, 2026-12-08, found by comparing this report against
    # Tally's own Sales Register: this read the store raw, so the 10
    # vouchers that exist in BOTH financial-year company books were
    # counted twice. Live, that overstated FY-to-date sales by about
    # Rs 75.7 lakh (report Rs 9.08 Cr vs Tally's register Rs 8.32 Cr) -
    # and it was HIGHER than Tally while covering a SHORTER period,
    # which is what gave it away.
    #
    # dedupe_cross_company_voucher_records() is the same helper the
    # analytics store (and therefore PermaBot) has always applied to
    # this exact entity; this caller simply never used it.
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_voucher_records

    sales_rows = [r["data"] for r in dedupe_cross_company_voucher_records(store.list_all("sales"))]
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
    """REAL BUG FIX, 2026-12-08, found by the new reconciliation check
    below: this used to read utils.outstanding_loader.load_outstanding(),
    which sums the append-only snapshot store across EVERY sync run and
    EVERY company. Today that made the daily report's ageing buckets
    total Rs 3,84,97,946.31 against a true bill-register total of
    Rs 1,23,89,053.08 — a Rs 2.61 crore overstatement, in the report
    that goes to Sir.

    It is the same defect fixed for the Outstanding page during the
    Excel-removal work (snapshot manifests, agent_core/tally_history/
    snapshot_manifest.py); this caller was simply never repointed. It now
    reads the SAME snapshot-correct source the Outstanding page and
    PermaBot use, so all three can never disagree again.
    """
    from agent_core.tally_history.data_as_of import get_tally_data_as_of_date

    as_of = get_tally_data_as_of_date()
    try:
        from agent_core.tally_history.bills_current import BUCKET_LABELS, current_receivables

        snapshot = current_receivables()
    except Exception as exc:  # noqa: BLE001
        return {"aging": {}, "aging_total": NOT_AVAILABLE, "overdue_total_90_plus": NOT_AVAILABLE, "top_overdue_customers": [], "data_as_of": as_of, "exception": f"Bill-wise outstanding detail could not be loaded ({exc})."}

    if not snapshot.available:
        return {"aging": {}, "aging_total": NOT_AVAILABLE, "overdue_total_90_plus": NOT_AVAILABLE, "top_overdue_customers": [], "data_as_of": as_of, "exception": snapshot.reason or "Bill-wise outstanding register returned no rows."}

    # Same six canonical bands, same order, now from the deduplicated
    # current snapshot rather than every run ever ingested.
    buckets = snapshot.buckets()
    aging = {f"{BUCKET_LABELS[name]} days": round(_safe_float(buckets.get(name)), 2) for name in BUCKET_LABELS}

    overdue_fields = ("days_90_180", "days_180_360", "days_360_plus")
    overdue_total = round(sum(_safe_float(buckets.get(f)) for f in overdue_fields), 2)

    top_overdue: list[dict[str, Any]] = []
    for entry in snapshot.by_party():
        amount = round(sum(_safe_float(entry.get(f)) for f in overdue_fields), 2)
        if amount <= 0:
            continue
        worst = next((BUCKET_LABELS[f] for f in reversed(overdue_fields) if _safe_float(entry.get(f)) > 0), "90+")
        top_overdue.append({
            "client_name": str(entry.get("party", "")),
            "overdue_amount": amount,
            "days_overdue_label": f"{worst} days",
        })
    top_overdue.sort(key=lambda e: -e["overdue_amount"])
    overdue_party_count = len(top_overdue)
    # Five, not ten (owner requirement, 2026-12-08: two pages for Sir).
    # The complete party-wise list is on the Outstanding page; this is
    # the "who do I call first" shortlist, not a register.
    top_overdue = top_overdue[:TOP_OVERDUE_LIST_CAP]

    return {
        "aging": aging,
        "aging_total": round(sum(aging.values()), 2) if aging else NOT_AVAILABLE,
        "overdue_total_90_plus": overdue_total,
        "top_overdue_customers": top_overdue,
        "overdue_party_count": overdue_party_count,
        "overdue_parties_not_shown": max(0, overdue_party_count - TOP_OVERDUE_LIST_CAP),
        "data_as_of": as_of,
    }


# Paise-level tolerance. The buckets and the bill-wise total are summed
# from the same rows, so anything beyond rounding means a real problem.
AGEING_RECONCILIATION_TOLERANCE = 1.0

# Owner requirement, 2026-12-08: two pages for Sir. The full party-wise
# register lives on the Outstanding page; the report carries a shortlist.
TOP_OVERDUE_LIST_CAP = 5


def reconcile_outstanding(outstanding: dict[str, Any], ageing: dict[str, Any]) -> dict[str, Any]:
    """Owner requirement, 2026-12-08: the outstanding total must equal the
    sum of the ageing buckets, or the report must show a reconciling line
    saying why it does not.

    It legitimately does not, and the reason is not an error: the HEADLINE
    is Tally's Balance Sheet ledger balance (the single setting in
    agent_core/outstanding_intelligence/headline_source.py, the same one
    the Outstanding page leads with), while the ageing buckets are summed
    from the bill register. Those two Tally reports disagree whenever a
    payment is posted on account without being allocated to a bill.

    So this returns BOTH totals and states the relationship explicitly,
    rather than silently showing one number above buckets that add to a
    different one.
    """
    headline = outstanding.get("total")
    bill_wise = outstanding.get("bill_wise_total")
    bucket_total = ageing.get("aging_total")

    out: dict[str, Any] = {
        "headline_total": headline,
        "headline_source_label": outstanding.get("headline_source_label"),
        "bill_wise_total": bill_wise,
        "ageing_bucket_total": bucket_total,
        "reconciling_line": outstanding.get("reconciling_line"),
    }

    # Do the buckets add up to the bill-wise register total? That one MUST
    # hold — both come from the same rows — so a mismatch here is a real
    # defect worth shouting about, not a Tally bookkeeping difference.
    if isinstance(bill_wise, (int, float)) and isinstance(bucket_total, (int, float)):
        diff = round(abs(bill_wise - bucket_total), 2)
        out["buckets_match_bill_wise"] = diff <= AGEING_RECONCILIATION_TOLERANCE
        out["buckets_vs_bill_wise_difference"] = diff
    else:
        out["buckets_match_bill_wise"] = None
        out["buckets_vs_bill_wise_difference"] = None

    # Does the headline differ from the bill-wise register? Expected while
    # the accountant is still allocating on-account payments.
    if isinstance(headline, (int, float)) and isinstance(bill_wise, (int, float)):
        gap = round(bill_wise - headline, 2)
        out["headline_vs_bill_wise_difference"] = gap
        out["headline_differs_from_bill_wise"] = abs(gap) > AGEING_RECONCILIATION_TOLERANCE
        if out["headline_differs_from_bill_wise"]:
            # TWO short lines, and "above" — owner report, 2026-12-13.
            # This block used to emit three paragraphs (the bills_current
            # reconciling_line, a headline-vs-register sentence, then a
            # four-line explanation) and the explanation said "the ageing
            # buckets BELOW", while the PDF prints them ABOVE it. Both the
            # length and the direction were wrong; the figures are
            # unchanged.
            #
            # Composed here, not in the PDF, so the email and anything
            # else reading the persisted record show the same two lines.
            out["summary_lines"] = [
                f"Headline {_inr_text(headline, 2)} is Tally's Balance Sheet ledger balance; "
                f"the ageing buckets above are Tally's bill register and add to {_inr_text(bill_wise, 2)}.",
                f"Difference {_inr_text(gap, 2)} = customer payments on account, "
                "not allocated to bills in Tally.",
            ]
    else:
        out["headline_vs_bill_wise_difference"] = None
        out["headline_differs_from_bill_wise"] = None

    return out


def compute_collections_section(report_date: date_cls) -> dict[str, Any]:
    from agent_core.tally_history.data_as_of import get_tally_data_as_of_date
    from agent_core.tally_history.store import get_tally_historical_store

    store = get_tally_historical_store()
    # Same cross-company double-count applies to receipts (same helper,
    # same entity shape) - fixed here together with sales above.
    from agent_core.tally_history.cross_company_dedup import dedupe_cross_company_voucher_records

    receipt_rows = [r["data"] for r in dedupe_cross_company_voucher_records(store.list_all("receipt"))]
    display_as_of = get_tally_data_as_of_date()
    receipt_as_of = _max_record_date(receipt_rows)

    window_start = report_date - timedelta(days=6)
    receipts_7d = _period_figure(receipt_rows, window_start, report_date, receipt_as_of, display_as_of)
    ageing = compute_ageing_and_overdue(report_date)

    return {"receipts_last_7_days": receipts_7d, **ageing}


# ---------------------------------------------------------------------------
# Stock
# ---------------------------------------------------------------------------


# Owner requirement, 2026-12-08: cap the critical-stock list at the top 15
# by urgency. Anything beyond that is a count, or belongs in the annex.
CRITICAL_STOCK_LIST_CAP = 15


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
            "critical_count": NOT_AVAILABLE, "low_cover_count": NOT_AVAILABLE,
            "watch_count": NOT_AVAILABLE, "out_of_stock_count": NOT_AVAILABLE,
            "critical_items": [], "watch_items": [], "out_of_stock_items": [],
            # Same keys as the OK path — a consumer must never have to
            # branch on which shape it got (the class of bug that made
            # "Not available" crash three callers on 2026-12-06).
            "action_items": [], "action_items_total": 0, "action_items_not_shown": 0,
            "dead_stock_count": NOT_AVAILABLE, "no_movement_count": NOT_AVAILABLE,
            "all_items_for_annex": [],
            "negative_stock": negative_stock, "smart_stock_as_of": None,
            "exception": plan.get("reason", "Smart Stock could not be computed."),
        }

    items = plan["items"]

    def _has_recent_demand(i: dict[str, Any]) -> bool:
        """Owner requirement, 2026-12-08: an item only belongs on the
        critical list if something actually moved in the last 90 days.
        A product nobody has ordered since last year being 'out of
        stock' is not an action for Sir — it is a catalogue entry.

        `distinct_sale_days_in_window` is the smart-stock calculator's
        own count over its CONSUMPTION_WINDOW_DAYS, which is already 90
        — so this reuses that window rather than inventing a second one."""
        return _safe_float(i.get("distinct_sale_days_in_window"), 0) > 0

    live = [i for i in items if _has_recent_demand(i)]
    dead = [i for i in items if not _has_recent_demand(i)]

    critical_items = [i for i in live if i["status"] == "CRITICAL"]
    watch_items = [i for i in live if i["status"] == "WATCH"]
    out_of_stock_items = [i for i in live if i["status"] == "OUT_OF_STOCK"]

    # Zero-stock items nobody has bought in 90 days: a COUNT only, never a
    # list. These were the bulk of the old report's stock pages.
    dead_out_of_stock = [i for i in dead if i["status"] == "OUT_OF_STOCK"]

    def _for_report(i: dict[str, Any]) -> dict[str, Any]:
        return {
            "product_name": i["product_name"],
            "current_stock": i["current_stock"],
            "days_of_cover": i["days_of_cover"],
            "reorder_qty": i["reorder_qty"],
            "avg_daily_qty": i.get("avg_daily_qty"),
        }

    def _by_urgency(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Least cover first — that is the order Sir should act in."""
        return sorted(rows, key=lambda i: i["days_of_cover"] if i["days_of_cover"] is not None else 0)

    # Negative stock is reported ONCE, here. It used to appear both as its
    # own alert block and again inside the out-of-stock list, which read
    # as two separate problems.
    negative_names = {str(n.get("item_name") or n.get("product_name") or "").strip().lower() for n in (negative_stock or [])}

    def _not_negative(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [i for i in rows if str(i["product_name"]).strip().lower() not in negative_names]

    critical_ranked = _by_urgency(_not_negative([_for_report(i) for i in critical_items]))
    oos_ranked = _by_urgency(_not_negative([_for_report(i) for i in out_of_stock_items]))

    # One combined "needs action" list, capped — the report shows the top
    # slice and says how many more there are, instead of pages of rows.
    action_items = _by_urgency(oos_ranked + critical_ranked)

    # REAL BUG FIX, 2026-12-13 (owner report): the headline said "1
    # Critical stock item" while the Stock section below it listed 14
    # items needing action, 13 of them at ZERO stock with real demand in
    # the last 90 days. The headline was counting only status==CRITICAL
    # (1-3 days of cover) and silently dropping every OUT_OF_STOCK item,
    # so the one number Sir reads first contradicted the list under it.
    #
    # Owner's rule, stated directly: "0 stock + demand = critical". That
    # is ALSO this app's own long-standing classification —
    # smart_stock_calculator.bucket_for_item() already folds
    # OUT_OF_STOCK into BUCKET_CRITICAL with the comment "zero stock is
    # never merely a 'watch' item". This report was the one consumer
    # that disagreed with it.
    #
    # So `critical_count` now means exactly what the list shows: zero
    # stock OR <= 3 days of cover, with demand in the last 90 days —
    # identical by construction to `action_items_total`, because it is
    # the same list. `low_cover_count` keeps the narrower
    # status==CRITICAL figure available for anyone who needs the split.
    critical_count = len(action_items)

    return {
        "stock_value": stock_value,
        "stock_value_as_of": value_as_of,
        # Zero stock OR <= 3 days cover, with demand — the same items the
        # "needs action" list below prints. See the note above.
        "critical_count": critical_count,
        # The narrower status==CRITICAL slice (has stock, but <= 3 days of
        # it), kept so the split is still available and so nothing that
        # wants the old meaning has to re-derive it.
        "low_cover_count": len(critical_ranked),
        "watch_count": len(_not_negative([_for_report(i) for i in watch_items])),
        "out_of_stock_count": len(oos_ranked),
        "critical_items": critical_ranked[:CRITICAL_STOCK_LIST_CAP],
        "watch_items": _by_urgency(_not_negative([_for_report(i) for i in watch_items]))[:CRITICAL_STOCK_LIST_CAP],
        "out_of_stock_items": oos_ranked[:CRITICAL_STOCK_LIST_CAP],
        "action_items": action_items[:CRITICAL_STOCK_LIST_CAP],
        "action_items_total": len(action_items),
        "action_items_not_shown": max(0, len(action_items) - CRITICAL_STOCK_LIST_CAP),
        # Count only, deliberately no list (owner requirement).
        "dead_stock_count": len(dead_out_of_stock),
        "no_movement_count": len(dead),
        "negative_stock": negative_stock,
        "smart_stock_as_of": plan.get("data_as_of"),
        # Kept unfiltered for the optional annex, so nothing is lost —
        # it is simply not in Sir's two pages by default.
        "all_items_for_annex": [_for_report(i) for i in _by_urgency(items)],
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

    # REAL BUG FIX, 2026-12-13 (owner report: "98 awaiting follow-up looks
    # too high, and top pending shows CPCL Rs 1.02 Cr").
    #
    # It WAS too high. This read quote_log.json directly and counted a
    # quotation as pending unless the follow-up overlay held an explicit
    # non-PENDING record for it — so 98 of the 111 quotations ever
    # written were "awaiting follow-up", including a Rs 1.02 Cr CPCL
    # quotation from 15 July (151 days old, long past its own printed
    # 30-day validity) sitting at the top of the list.
    #
    # The app already had the correct rule, in ONE place:
    # followup_engine.build_followup_dashboard() — the same function the
    # Quotation Follow-up page and Business Performance already use. This
    # report simply never called it and hand-rolled a weaker filter
    # instead. Now it calls it, so the report and that page cannot
    # disagree.
    #
    # THE RULE, in full (what "really open" means here):
    #   1. Not a duplicate re-issue of the same (client, date) — the
    #      earliest of each group stays, the rest are excluded.
    #   2. Not already AWARDED / LOST / CANCELLED, by either real signal:
    #      the Portal `status` on the quote_log record, or an `offer_no`
    #      match in data/awarded.json (followup_engine.closed_quote_nos()).
    #   3. No human decision recorded in the follow-up overlay
    #      (ACCEPTED / REJECTED / EXPIRED / CONVERTED all close it).
    #   4. AGE CUTOFF: still inside its own validity — quotation date +
    #      FollowUpConfig.default_validity_days, which is 30 days, the
    #      same 30 days every generated quotation's own terms print
    #      ("Prices are valid for 30 days"). Past that it is EXPIRED, not
    #      pending. This is the cutoff that drops CPCL.
    try:
        from agent_core.daily_reporting.report_store import today_ist
        from agent_core.quotation_followup.followup_config_store import get_followup_config_store
        from agent_core.quotation_followup.followup_engine import build_followup_dashboard
        from agent_core.quotation_followup.followup_task_store import get_followup_task_store
        from agent_core.quotation_followup.quotation_status_store import get_quotation_status_store

        dashboard = build_followup_dashboard(
            get_followup_config_store().get(), today_ist(),
            get_quotation_status_store(), get_followup_task_store(),
        )
        open_quotes = dashboard["pending"]
        open_sorted = sorted(open_quotes, key=lambda q: q.get("grand_total") or 0, reverse=True)
        # Three, not five (owner requirement, 2026-12-08: two pages for
        # Sir). The count line above still reports the real total, so
        # nothing is hidden - only the biggest three are itemised.
        quotations_top5 = [
            {
                "client": q.get("client_name") or "",
                "amount": q.get("grand_total"),
                # Added 2026-12-13 so "really open" is checkable on the
                # page rather than taken on trust.
                "quote_no": q.get("quote_no"),
                "quote_date": q.get("date"),
                "days_to_expiry": q.get("days_to_expiry"),
            }
            for q in open_sorted[:3]
        ]
        quotations_count = len(open_quotes)
        quotations_basis = (
            "Open = not awarded/lost/cancelled, no follow-up decision recorded, not a duplicate, "
            f"and within {get_followup_config_store().get().default_validity_days} days of the quotation date."
        )
        quotations_excluded = {
            "expired_past_validity": len(dashboard.get("expired_unresolved") or []),
            "awarded_lost_or_cancelled": dashboard.get("excluded_closed_count", 0),
            "duplicate_reissues": dashboard.get("excluded_duplicate_count", 0),
            "accepted_awaiting_conversion": len(dashboard.get("accepted_awaiting_conversion") or []),
        }
    except Exception:  # noqa: BLE001
        quotations_top5, quotations_count = [], NOT_AVAILABLE
        quotations_basis, quotations_excluded = None, {}

    return {
        "pending_approvals_count": approvals_count, "pending_approvals_top5": approvals_top5,
        "pending_quotations_count": quotations_count, "pending_quotations_top5": quotations_top5,
        "pending_quotations_basis": quotations_basis,
        "pending_quotations_excluded": quotations_excluded,
    }


# ---------------------------------------------------------------------------
# Headline tiles + today's 3 actions
# ---------------------------------------------------------------------------


def compute_payables_section() -> dict[str, Any]:
    """What WE owe — owner request, 2026-12-13. The report covered
    receivables in detail and payables not at all.

    `total` is Tally's own Sundry Creditors Balance-Sheet group total, the
    same figure and the same source as the Outstanding page's payables
    headline (bills_current.headline_for(PAYABLE)) — deliberately NOT a
    sum of the bill register, because the two disagree and the group
    total is the one the owner treats as authoritative. The bill-wise
    total is reported alongside so the difference is visible rather than
    hidden, exactly as the receivables side already does.

    Top suppliers come from the bill register (the group total has no
    party breakdown), so they will not add up to `total`. Said plainly in
    `top_suppliers_basis` rather than left for the reader to trip over."""
    from agent_core.tally_history.bills_current import (
        PAYABLE,
        current_payables,
        headline_for,
        snapshot_is_exact,
    )

    try:
        headline = headline_for(PAYABLE)
        snapshot = current_payables()
    except Exception as exc:  # noqa: BLE001 — a section must never crash the report
        return {
            "total": NOT_AVAILABLE, "total_source": None, "data_as_of": None,
            "bill_wise_total": NOT_AVAILABLE, "bill_count": NOT_AVAILABLE,
            "supplier_count": NOT_AVAILABLE, "top_suppliers": [],
            "top_suppliers_basis": None, "exception": str(exc),
        }

    total = headline.get("amount") if headline.get("available") else NOT_AVAILABLE
    top_suppliers: list[dict[str, Any]] = []
    if snapshot.available:
        top_suppliers = [
            {"name": p["party"], "amount": p["total_outstanding"], "bill_count": p["bill_count"],
             "max_overdue_days": p["max_overdue_days"]}
            for p in snapshot.by_party()[:5]
        ]

    return {
        "total": total if total is not None else NOT_AVAILABLE,
        "total_source": headline.get("source_label"),
        "data_as_of": headline.get("synced_at"),
        "bill_wise_total": snapshot.total if snapshot.available else NOT_AVAILABLE,
        "bill_count": snapshot.bill_count if snapshot.available else NOT_AVAILABLE,
        "supplier_count": snapshot.party_count if snapshot.available else NOT_AVAILABLE,
        "top_suppliers": top_suppliers,
        "top_suppliers_basis": "Tally Bills Payable register (party-wise); the total above is Tally's Sundry Creditors group balance, so the two need not agree.",
        "snapshot_is_exact": snapshot_is_exact(PAYABLE),
    }


def compute_pnl_section() -> dict[str, Any]:
    """FY-to-date profitability — owner request, 2026-12-13.

    Reads `smart_accounts.calculate_pl()`, which is EXACTLY what the P&L
    page serves (fastapi_service/routers/accounts.py's /accounts/pl), so
    the report and that page can never disagree.

    `data_source` is carried through and must be shown. In Tally-only
    mode calculate_pl() reads Tally's own P&L; if Tally has no P&L for
    the period — or is simply unreachable — it falls back to a labelled
    HEURISTIC ESTIMATE. That fallback is real accounting-shaped output
    with a fabricated basis, so a reader has to be told which one they
    are looking at. Observed live on 2026-12-12 returning
    `heuristic_estimate` with net profit -Rs 1,80,000 while Tally was
    down; the figure looked plausible and was meaningless."""
    try:
        from smart_accounts import calculate_pl

        pl = calculate_pl() or {}
    except Exception as exc:  # noqa: BLE001
        return {
            "net_profit": NOT_AVAILABLE, "revenue": NOT_AVAILABLE, "gross_profit": NOT_AVAILABLE,
            "data_source": None, "is_real_tally_data": False, "exception": str(exc),
        }

    source = pl.get("data_source")
    return {
        "net_profit": pl.get("net_profit", NOT_AVAILABLE),
        "revenue": pl.get("total_revenue", pl.get("billing_revenue", NOT_AVAILABLE)),
        "gross_profit": pl.get("gross_profit", NOT_AVAILABLE),
        "np_margin": pl.get("np_margin"),
        "data_source": source,
        # The one thing a reader must not have to infer.
        "is_real_tally_data": source == "tally",
    }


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
            # Indian grouping — see _inr_text(). This line read
            # "Rs 444,208 overdue" beside correctly grouped tiles.
            "why": f"{_inr_text(c['overdue_amount'])} overdue, {c['days_overdue_label']}.",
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


def todays_actions_heading(actions: list[dict[str, str]]) -> str:
    """The one place the actions heading is worded.

    REAL BUG FIX, 2026-12-13 (owner report): the PDF counted what it was
    about to print, but BOTH email bodies hard-coded "Today's 3 actions"
    and then listed however many there actually were — two, in the 13-Dec
    report. The PDF's own correct logic lived inline in pdf_report.py
    where the email could not reach it, so the two drifted the moment one
    was fixed. Now there is one function and three callers (the PDF, the
    plain-text email part, the HTML email part), so the heading can never
    disagree with the list again — in either channel."""
    if not actions:
        return "Today's actions"
    return f"Today's {len(actions)} action{'' if len(actions) == 1 else 's'}"


# ---------------------------------------------------------------------------
# Data notes
# ---------------------------------------------------------------------------


# Owner requirement, 2026-12-08: anything older than ONE day is stale and
# must be shouted about at the TOP of the report, not mentioned in a
# footnote. The 2026-11-26 report carried 52-day-old sales data with the
# only warning buried mid-page.
STALENESS_THRESHOLD_DAYS = 1


def _age_in_days(as_of: str | None, report_date: date_cls) -> int | None:
    """Whole days between a source's own as-of date and the report date.
    None when the source never reported a date at all — which is treated
    as stale further down, because an undated figure is not evidence of
    freshness."""
    if not as_of:
        return None
    parsed = _parse_iso(str(as_of)[:10])
    if parsed is None:
        return None
    return (report_date - parsed).days


def compute_data_freshness(
    sales: dict[str, Any],
    outstanding: dict[str, Any],
    stock: dict[str, Any],
    dispatch: dict[str, Any],
    report_date: date_cls,
) -> dict[str, Any]:
    """The red banner's data. Every source the report leads with is dated
    and aged here; anything older than STALENESS_THRESHOLD_DAYS (or
    carrying no date at all) is flagged.

    Returns `is_stale` plus one line per stale source naming the figure
    and the date it actually runs to, so Sir can see at a glance which
    numbers are current and which are not."""
    sources = [
        ("Sales", sales.get("data_as_of")),
        ("Outstanding", outstanding.get("data_as_of")),
        ("Stock", (stock.get("stock_value_as_of") or "")[:10] or None),
        ("Dispatch", dispatch.get("as_of_date")),
    ]

    rows: list[dict[str, Any]] = []
    for name, as_of in sources:
        age = _age_in_days(as_of, report_date)
        # No date at all is stale: an undated figure cannot be shown as current.
        stale = age is None or age > STALENESS_THRESHOLD_DAYS
        rows.append({"source": name, "data_as_of": as_of, "age_days": age, "is_stale": stale})

    stale_rows = [r for r in rows if r["is_stale"]]
    lines: list[str] = []
    for r in stale_rows:
        if r["data_as_of"]:
            lines.append(f"{r['source']}: data only up to {r['data_as_of']} ({r['age_days']} days old).")
        else:
            lines.append(f"{r['source']}: no data received — nothing to report.")

    return {
        "is_stale": bool(stale_rows),
        "threshold_days": STALENESS_THRESHOLD_DAYS,
        "sources": rows,
        "stale_sources": [r["source"] for r in stale_rows],
        "banner_title": (
            f"STALE DATA — {len(stale_rows)} of {len(rows)} sources are not current"
            if stale_rows
            else "All data sources are current"
        ),
        "banner_lines": lines,
    }


def compute_data_notes(
    sales: dict[str, Any],
    stock: dict[str, Any],
    dispatch: dict[str, Any],
    freshness: dict[str, Any] | None = None,
) -> list[str]:
    """Owner requirement, 2026-12-08: say a missing-or-stale thing ONCE,
    clearly. When the red banner at the top has already named a source as
    stale, repeating its date down here is noise that also pushed the
    report onto an extra page. A source that is CURRENT still gets its
    note, because the banner says nothing about it.

    `freshness` is optional purely so the existing callers and tests that
    pass three arguments keep working unchanged."""
    stale = set((freshness or {}).get("stale_sources") or [])
    notes: list[str] = []
    if sales.get("data_as_of") and "Sales" not in stale and "Outstanding" not in stale:
        notes.append(f"Sales and outstanding: Tally data up to {sales['data_as_of']}.")
    if stock.get("stock_value_as_of") and "Stock" not in stale:
        notes.append(f"Stock value: Tally stock data refreshed on {stock['stock_value_as_of'][:10]}.")
    if dispatch.get("as_of_date"):
        if "Dispatch" not in stale:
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
    # Owner request, 2026-12-13 — the report had receivables in detail
    # and neither payables nor profitability at all.
    payables = compute_payables_section()
    pnl = compute_pnl_section()

    headline = compute_headline(sales, outstanding, collections, stock)
    actions = compute_todays_actions(collections, stock, tenders)
    # Owner requirements, 2026-12-08 — the staleness banner belongs at the
    # TOP of the report, and the outstanding headline must be reconciled
    # against the ageing buckets rather than printed above them silently.
    freshness = compute_data_freshness(sales, outstanding, stock, dispatch, report_date)
    outstanding_reconciliation = reconcile_outstanding(outstanding, collections)
    # After freshness, so a stale source is stated once (in the banner)
    # rather than twice (banner + footer).
    data_notes = compute_data_notes(sales, stock, dispatch, freshness)

    return {
        "report_date": report_date.isoformat(),
        "data_freshness": freshness,
        "outstanding_reconciliation": outstanding_reconciliation,
        "headline": headline,
        "todays_actions": actions,
        "sales": sales,
        "collections": collections,
        "payables": payables,
        "pnl": pnl,
        "stock": stock,
        "dispatch": dispatch,
        "tenders": tenders,
        "approvals_and_quotations": approvals_quotations,
        "data_notes": data_notes,
    }

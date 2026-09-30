"""Deterministic Tally-scoped analytics — Phase 8 of the Tally AI Agent
spec. Every function here is a plain aggregation over
agent_core.tally_history's real, persisted store (never Excel, never a
re-derived Pattern Intelligence calculation) — this is what makes the
Tally AI Agent layer (agent.py) grounded: it interprets what these
functions already computed, never invents a number of its own.

Business-level functions are deliberately scoped to canonical customers
that have ACTUALLY been observed in tally_history (never the full 708-row
real customer_identity_store, which would require iterating every
Customer 360 in the system — a known, separate performance
characteristic of agent_core.pattern_intelligence.business_patterns.
customer_activity_concentration() at real production scale, not
reproduced here).
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

_SALE_LIKE_ENTITY_TYPES = ("sales", "receipt")
TOP_N_DEFAULT = 10


def _store():
    from agent_core.tally_history.store import get_tally_historical_store

    return get_tally_historical_store()


def observed_canonical_customer_ids(entity_types: tuple[str, ...] = ("sales", "purchase", "receipt", "payment", "outstanding")) -> set[str]:
    """The real, bounded set of canonical_customer_id values actually
    tagged on real tally_history records — never the full identity store.
    Empty today (Tally unavailable, 0 real tally_history records) —
    reported honestly, not padded."""
    store = _store()
    ids: set[str] = set()
    for entity_type in entity_types:
        for record in store.list_all(entity_type):
            cid = record.get("data", {}).get("canonical_customer_id")
            if cid:
                ids.add(cid)
    return ids


def record_counts() -> dict[str, int]:
    from agent_core.tally_history.keys import STABLE_FIELDS

    store = _store()
    return {entity_type: store.count(entity_type) for entity_type in STABLE_FIELDS}


def top_customers_by_tally_sales(limit: int = TOP_N_DEFAULT) -> dict[str, Any]:
    """Real aggregation over tally_history's own `sales` entity records
    only — grouped by party, summed amount. NOT the same computation as
    agent_core.pattern_intelligence.business_patterns.
    customer_activity_concentration() (which merges every source across
    every canonical customer in the whole identity store)."""
    store = _store()
    sales = store.list_all("sales")
    if not sales:
        return {"status": "NOT_AVAILABLE", "reason": "No real Tally sales records have been ingested yet in this environment.", "customers": []}

    totals: dict[str, float] = defaultdict(float)
    counts: dict[str, int] = defaultdict(int)
    canonical_ids: dict[str, str | None] = {}
    for record in sales:
        data = record.get("data", {})
        party = data.get("party") or "UNKNOWN"
        totals[party] += float(data.get("amount") or 0)
        counts[party] += 1
        canonical_ids[party] = data.get("canonical_customer_id")

    ranked = sorted(
        ({"party": p, "canonical_customer_id": canonical_ids[p], "total_sales": round(totals[p], 2), "transaction_count": counts[p]} for p in totals),
        key=lambda r: r["total_sales"], reverse=True,
    )
    return {"status": "OBSERVED", "customers": ranked[:limit], "total_customers_observed": len(ranked)}


def customers_with_tally_outstanding(limit: int = TOP_N_DEFAULT) -> dict[str, Any]:
    """Real aggregation over tally_history's own `outstanding` entity
    records — the LATEST observation per party (an outstanding record is a
    point-in-time balance snapshot, never summed across syncs — same
    principle agent_core.customer_history.profile already uses)."""
    store = _store()
    records = store.list_all("outstanding")
    if not records:
        return {"status": "NOT_AVAILABLE", "reason": "No real Tally outstanding records have been ingested yet in this environment.", "customers": []}

    latest_by_party: dict[str, dict[str, Any]] = {}
    for record in records:
        data = record.get("data", {})
        party = data.get("party") or "UNKNOWN"
        due_date = data.get("due_date") or ""
        existing = latest_by_party.get(party)
        if existing is None or due_date >= existing.get("due_date", ""):
            latest_by_party[party] = data

    ranked = sorted(
        ({"party": p, "canonical_customer_id": d.get("canonical_customer_id"), "pending": round(float(d.get("pending") or 0), 2), "overdue_days": d.get("overdue_days")} for p, d in latest_by_party.items()),
        key=lambda r: r["pending"], reverse=True,
    )
    return {"status": "OBSERVED", "customers": ranked[:limit], "total_customers_observed": len(ranked)}


def _entity_trend(entity_type: str, label: str) -> dict[str, Any]:
    """Period-over-period trend on ANY voucher-shaped tally_history entity
    — reuses agent_core.pattern_intelligence.trend's already-built,
    already-tested split/classify math (Phase 32); no new trend logic.
    Shared by sales/receipt/payment trend intents so there is exactly one
    trend implementation for the whole Tally AI Agent."""
    from agent_core.pattern_intelligence.trend import classify_change, split_periods

    store = _store()
    records = store.list_all(entity_type)
    dated_values = [(r["data"]["date"], float(r["data"].get("amount") or 0)) for r in records if r.get("data", {}).get("date")]
    if not dated_values:
        return {"status": "NOT_AVAILABLE", "reason": f"No real, dated Tally {label} records have been ingested yet in this environment."}

    split = split_periods(dated_values)
    if split is None:
        return {"status": "INSUFFICIENT_DATA", "reason": f"Not enough dated Tally {label} history to compute a trend ({len(dated_values)} record(s)).", "record_count": len(dated_values)}

    change = classify_change(split["period_1_total"], split["period_2_total"])
    return {"status": "OBSERVED", "direction": change["direction"], "pct_change": change["pct_change"], "period": split, "record_count": len(dated_values)}


def tally_sales_trend() -> dict[str, Any]:
    return _entity_trend("sales", "sales")


def tally_receipt_trend() -> dict[str, Any]:
    return _entity_trend("receipt", "receipt")


def tally_payment_trend() -> dict[str, Any]:
    return _entity_trend("payment", "payment")


def _entity_total(entity_type: str, label: str) -> dict[str, Any]:
    store = _store()
    records = store.list_all(entity_type)
    if not records:
        return {"status": "NOT_AVAILABLE", "reason": f"No real Tally {label} records have been ingested yet in this environment.", "total": 0.0, "record_count": 0}
    total = round(sum(float(r["data"].get("amount") or 0) for r in records), 2)
    return {"status": "OBSERVED", "total": total, "record_count": len(records)}


def receipts_total() -> dict[str, Any]:
    return _entity_total("receipt", "receipt")


def payments_total() -> dict[str, Any]:
    return _entity_total("payment", "payment")


def journal_activity() -> dict[str, Any]:
    return _entity_total("journal", "journal")


def contra_activity() -> dict[str, Any]:
    return _entity_total("contra", "contra")


def financial_activity_summary() -> dict[str, Any]:
    """Real, bounded receipts + payments + journal + contra totals/counts
    in one call — the "financial activity" business question."""
    parts = {
        "receipts": receipts_total(),
        "payments": payments_total(),
        "journal": journal_activity(),
        "contra": contra_activity(),
    }
    any_observed = any(p["status"] == "OBSERVED" for p in parts.values())
    return {"status": "OBSERVED" if any_observed else "NOT_AVAILABLE", **parts}


def customers_with_payment_activity(limit: int = TOP_N_DEFAULT) -> dict[str, Any]:
    """Real aggregation over tally_history's `receipt` + `payment` entity
    records, grouped by party."""
    store = _store()
    records = store.list_all("receipt") + store.list_all("payment")
    if not records:
        return {"status": "NOT_AVAILABLE", "reason": "No real Tally receipt/payment records have been ingested yet in this environment.", "customers": []}

    totals: dict[str, float] = defaultdict(float)
    counts: dict[str, int] = defaultdict(int)
    canonical_ids: dict[str, str | None] = {}
    for record in records:
        data = record.get("data", {})
        party = data.get("party") or "UNKNOWN"
        totals[party] += float(data.get("amount") or 0)
        counts[party] += 1
        canonical_ids[party] = data.get("canonical_customer_id")

    ranked = sorted(
        ({"party": p, "canonical_customer_id": canonical_ids[p], "total_amount": round(totals[p], 2), "transaction_count": counts[p]} for p in totals),
        key=lambda r: r["total_amount"], reverse=True,
    )
    return {"status": "OBSERVED", "customers": ranked[:limit], "total_customers_observed": len(ranked)}


def sales_by_month() -> dict[str, Any]:
    """Real calendar-month-bucketed totals over tally_history's `sales`
    entity — distinct from tally_sales_trend()'s two-period split: this
    returns every real month observed, not a before/after comparison."""
    store = _store()
    sales = store.list_all("sales")
    dated = [(r["data"]["date"], float(r["data"].get("amount") or 0)) for r in sales if r.get("data", {}).get("date")]
    if not dated:
        return {"status": "NOT_AVAILABLE", "reason": "No real, dated Tally sales records have been ingested yet in this environment.", "months": []}

    by_month: dict[str, dict[str, Any]] = defaultdict(lambda: {"total_sales": 0.0, "transaction_count": 0})
    for date_str, amount in dated:
        month_key = date_str[:7]  # YYYY-MM — a real calendar month from the record's own real date
        by_month[month_key]["total_sales"] += amount
        by_month[month_key]["transaction_count"] += 1

    months = [
        {"month": m, "total_sales": round(by_month[m]["total_sales"], 2), "transaction_count": by_month[m]["transaction_count"]}
        for m in sorted(by_month)
    ]
    return {"status": "OBSERVED", "months": months}


def recent_sales_activity(limit: int = TOP_N_DEFAULT) -> dict[str, Any]:
    """The real, most-recently-dated Tally sales records — a factual
    activity feed, never a ranking or a score."""
    store = _store()
    sales = [r for r in store.list_all("sales") if r.get("data", {}).get("date")]
    if not sales:
        return {"status": "NOT_AVAILABLE", "reason": "No real, dated Tally sales records have been ingested yet in this environment.", "records": []}

    ranked = sorted(sales, key=lambda r: r["data"]["date"], reverse=True)[:limit]
    records = [
        {
            "date": r["data"]["date"], "party": r["data"].get("party"), "canonical_customer_id": r["data"].get("canonical_customer_id"),
            "amount": r["data"].get("amount"), "voucher_no": r["data"].get("voucher_no"),
        }
        for r in ranked
    ]
    return {"status": "OBSERVED", "records": records}


# -- Period comparison (Step 6) ------------------------------------------
# Calendar-based boundaries — an explicit, documented TECHNICAL default,
# never presented as a business/fiscal-year rule (this project's fiscal
# convention lives in utils.sales_loader's Apr-Mar "years", a completely
# separate concept this function does not touch or assume).

PERIOD_TYPE_MONTH = "month"
PERIOD_TYPE_QUARTER = "quarter"
PERIOD_TYPE_YEAR = "year"
PERIOD_TYPE_CUSTOM = "custom"


def _month_bounds(d) -> tuple[Any, Any]:
    import calendar

    last_day = calendar.monthrange(d.year, d.month)[1]
    return d.replace(day=1), d.replace(day=last_day)


def _quarter_bounds(d) -> tuple[Any, Any]:
    import calendar

    q_start_month = ((d.month - 1) // 3) * 3 + 1
    q_end_month = q_start_month + 2
    last_day = calendar.monthrange(d.year, q_end_month)[1]
    return d.replace(month=q_start_month, day=1), d.replace(month=q_end_month, day=last_day)


def _year_bounds(d) -> tuple[Any, Any]:
    return d.replace(month=1, day=1), d.replace(month=12, day=31)


def _previous_period(start, end, period_type: str):
    from datetime import timedelta

    if period_type == PERIOD_TYPE_MONTH:
        prev_end = start - timedelta(days=1)
        return _month_bounds(prev_end)
    if period_type == PERIOD_TYPE_QUARTER:
        prev_end = start - timedelta(days=1)
        return _quarter_bounds(prev_end)
    if period_type == PERIOD_TYPE_YEAR:
        return start.replace(year=start.year - 1), end.replace(year=end.year - 1)
    span = (end - start).days
    return start - timedelta(days=span + 1), start - timedelta(days=1)


def period_comparison(
    period_type: str = PERIOD_TYPE_MONTH,
    entity_type: str = "sales",
    custom_period_a: tuple[str, str] | None = None,
    custom_period_b: tuple[str, str] | None = None,
) -> dict[str, Any]:
    """Deterministic period comparison (Step 6). `period_type` one of
    month/quarter/year compares the CURRENT such period (as of today)
    against the immediately preceding one, using real calendar boundaries.
    `period_type="custom"` requires explicit custom_period_a/b (each an
    (iso_from, iso_to) pair) — a genuinely different, user-specified
    comparison, never inferred. Only ever computed when real, dated
    tally_history records actually fall inside BOTH periods; otherwise
    returns INSUFFICIENT_DATA with an exact explanation — never a
    fabricated comparison."""
    from datetime import date, datetime

    from agent_core.pattern_intelligence.trend import classify_change

    store = _store()
    records = store.list_all(entity_type)
    dated = [(r["data"]["date"], float(r["data"].get("amount") or 0)) for r in records if r.get("data", {}).get("date")]
    if not dated:
        return {"status": "NOT_AVAILABLE", "reason": f"No real, dated Tally {entity_type} records have been ingested yet in this environment."}

    if period_type == PERIOD_TYPE_CUSTOM:
        if not custom_period_a or not custom_period_b:
            return {"status": "INSUFFICIENT_DATA", "reason": "period_type=custom requires both custom_period_a and custom_period_b date ranges."}
        a_start, a_end = custom_period_a
        b_start, b_end = custom_period_b
    else:
        today = date.today()
        bounds_fn = {PERIOD_TYPE_MONTH: _month_bounds, PERIOD_TYPE_QUARTER: _quarter_bounds, PERIOD_TYPE_YEAR: _year_bounds}.get(period_type)
        if bounds_fn is None:
            return {"status": "INSUFFICIENT_DATA", "reason": f"Unsupported period_type {period_type!r} — use month, quarter, year, or custom."}
        current_start, current_end = bounds_fn(today)
        prev_start, prev_end = _previous_period(current_start, current_end, period_type)
        a_start, a_end, b_start, b_end = prev_start.isoformat(), prev_end.isoformat(), current_start.isoformat(), min(current_end, today).isoformat()

    def _sum_in_range(lo: str, hi: str) -> tuple[float, int]:
        matching = [amt for d, amt in dated if lo <= d <= hi]
        return round(sum(matching), 2), len(matching)

    total_a, count_a = _sum_in_range(a_start, a_end)
    total_b, count_b = _sum_in_range(b_start, b_end)

    if count_a == 0 or count_b == 0:
        return {
            "status": "INSUFFICIENT_DATA",
            "reason": f"At least one of the two periods has no real, dated Tally {entity_type} records ({count_a} in period A, {count_b} in period B).",
            "period_a": {"start": a_start, "end": a_end, "total": total_a, "record_count": count_a},
            "period_b": {"start": b_start, "end": b_end, "total": total_b, "record_count": count_b},
        }

    change = classify_change(total_a, total_b)
    return {
        "status": "OBSERVED",
        "period_a": {"start": a_start, "end": a_end, "total": total_a, "record_count": count_a},
        "period_b": {"start": b_start, "end": b_end, "total": total_b, "record_count": count_b},
        "direction": change["direction"],
        "pct_change": change["pct_change"],
    }


_DATED_VOUCHER_ENTITY_TYPES = ("sales", "purchase", "receipt", "payment", "journal", "contra", "sales_return", "purchase_return")


def historical_date_range() -> dict[str, Any]:
    """The real earliest/latest transaction DATE across every real,
    dated voucher-shaped tally_history record — never a fabricated
    "since inception" claim; None on both ends when no real dated record
    exists yet."""
    store = _store()
    all_dates: list[str] = []
    for entity_type in _DATED_VOUCHER_ENTITY_TYPES:
        for record in store.list_all(entity_type):
            d = record.get("data", {}).get("date")
            if d:
                all_dates.append(d)
    if not all_dates:
        return {"earliest_transaction_date": None, "latest_transaction_date": None}
    return {"earliest_transaction_date": min(all_dates), "latest_transaction_date": max(all_dates)}


def business_summary() -> dict[str, Any]:
    """Real, bounded record counts + last-sync metadata from the real
    tally_history store — the single-glance "how much Tally data exists"
    view the Tally AI Command Center UI (Phase 9) also shows."""
    store = _store()
    meta = store.get_meta()
    counts = record_counts()
    return {
        "status": "OBSERVED" if meta["total_records"] > 0 else "NOT_AVAILABLE",
        "record_counts": counts,
        "total_records": meta["total_records"],
        "last_sync_at": meta["last_run_at"],
        "sync_run_count": meta["run_count"],
        "observed_canonical_customers": len(observed_canonical_customer_ids()),
        **historical_date_range(),
    }

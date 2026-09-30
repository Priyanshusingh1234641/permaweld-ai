"""Customer-scoped Pattern Intelligence — Phase 32.

Every function here operates on a canonical_customer_id that ALREADY
resolved to a real, existing CanonicalCustomerRecord — i.e. VERIFIED, in
agent_core.customer_identity.service's own vocabulary (EXACT/ALIAS/NEW
match, never a pending MATCH_REVIEW_REQUIRED/CONFLICT candidate, which
lives in the store's separate `reviews` collection and is never returned
by store.get_canonical()). Identity safety (Phase 32 Part 8) is therefore
enforced structurally, not by a separate status check: an unresolved
review_id or a genuinely unknown id both produce NOT_FOUND here, exactly
as agent_core.customer_identity.customer_360.build_customer_360() already
behaves for the same reason.

No new Customer 360/history calculation is duplicated — every pattern is
computed from agent_core.customer_identity.customer_360.build_customer_360()'s
own already-merged (canonical name + verified aliases), already-deduped
`historical_activity_timeline` and `products_purchased` fields.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from agent_core.customer_identity.customer_360 import build_customer_360
from agent_core.customer_identity.store import CustomerIdentityStore, get_customer_identity_store
from agent_core.pattern_intelligence.models import (
    STATUS_INSUFFICIENT_DATA,
    STATUS_NO_DATA,
    STATUS_OBSERVED,
    STATUS_UNAVAILABLE,
    build_pattern_record,
)
from agent_core.pattern_intelligence.trend import classify_change, is_unusual_change, split_periods

SCOPE = "CUSTOMER"


def _dated(events: list[dict[str, Any]], value_fn) -> list[tuple[str, float]]:
    out = []
    for e in events:
        d = e.get("event_date")
        if not d:
            continue
        v = value_fn(e)
        if v is None:
            continue
        out.append((d, v))
    return out


def _sources(events: list[dict[str, Any]]) -> list[str]:
    return [e["source"] for e in events if e.get("source")]


def _trend_pattern(pattern_type: str, events: list[dict[str, Any]], canonical_customer_id: str, value_fn, unit: str) -> dict[str, Any]:
    dated_values = _dated(events, value_fn)
    if not events:
        return build_pattern_record(
            pattern_type=pattern_type, scope=SCOPE, canonical_customer_id=canonical_customer_id,
            status=STATUS_NO_DATA, summary=f"No {unit} activity found for this customer.",
            metrics={}, period=None, evidence_count=0, source_categories=[],
        )
    split = split_periods(dated_values)
    if split is None:
        return build_pattern_record(
            pattern_type=pattern_type, scope=SCOPE, canonical_customer_id=canonical_customer_id,
            status=STATUS_INSUFFICIENT_DATA,
            summary=f"Not enough dated {unit} history yet to compute a period-over-period trend ({len(dated_values)} dated record(s)).",
            metrics={"total_records": len(events), "dated_records": len(dated_values)},
            period=None, evidence_count=len(events), source_categories=_sources(events),
        )
    change = classify_change(split["period_1_total"], split["period_2_total"])
    unusual = is_unusual_change(change["pct_change"])
    pct_note = f", {change['pct_change']}% change" if change["pct_change"] is not None else ""
    summary = (
        f"{unit.capitalize()} {change['direction'].lower()} "
        f"({split['period_1_total']} -> {split['period_2_total']}{pct_note}) "
        f"comparing {split['period_1_start']}..{split['period_1_end']} to {split['period_2_start']}..{split['period_2_end']}."
    )
    return build_pattern_record(
        pattern_type=pattern_type, scope=SCOPE, canonical_customer_id=canonical_customer_id,
        status=STATUS_OBSERVED, summary=summary,
        metrics={**change, "unusual_change": unusual},
        period=split, evidence_count=len(events), source_categories=_sources(events),
        provenance={"engineering_default_trend_threshold_pct": 15.0, "engineering_default_anomaly_threshold_pct": 40.0},
    )


def activity_trend(timeline: list[dict[str, Any]], canonical_customer_id: str) -> dict[str, Any]:
    return _trend_pattern("CUSTOMER_ACTIVITY_TREND", timeline, canonical_customer_id, lambda e: 1.0, "transaction activity")


def sales_trend(timeline: list[dict[str, Any]], canonical_customer_id: str) -> dict[str, Any]:
    sales_events = [e for e in timeline if e.get("event_type") in ("SALE", "INVOICE") and e.get("amount") is not None]
    return _trend_pattern("CUSTOMER_SALES_TREND", sales_events, canonical_customer_id, lambda e: e["amount"], "sales amount")


def outstanding_trend(timeline: list[dict[str, Any]], canonical_customer_id: str) -> dict[str, Any]:
    outstanding_events = [e for e in timeline if e.get("event_type") == "OUTSTANDING_OBSERVATION"]
    pattern = _trend_pattern(
        "CUSTOMER_OUTSTANDING_TREND", outstanding_events, canonical_customer_id,
        lambda e: e.get("amount") if e.get("amount") is not None else None, "outstanding amount",
    )
    if outstanding_events:
        dated = [e for e in outstanding_events if e.get("event_date")]
        latest = sorted(dated, key=lambda e: e["event_date"])[-1] if dated else outstanding_events[-1]
        pattern["metrics"]["latest_observed_outstanding_amount"] = latest.get("amount")
        pattern["metrics"]["observation_count"] = len(outstanding_events)
        pattern.setdefault("provenance", {})["note"] = (
            "An outstanding observation is a point-in-time balance snapshot, not proof of "
            "payment behavior — no payment-behavior conclusion is drawn here."
        )
    return pattern


def quotation_activity(timeline: list[dict[str, Any]], canonical_customer_id: str) -> dict[str, Any]:
    quotation_events = [e for e in timeline if e.get("event_type") == "QUOTATION"]
    pattern = _trend_pattern("CUSTOMER_QUOTATION_ACTIVITY", quotation_events, canonical_customer_id, lambda e: e.get("amount") or 0.0, "quotation amount")
    pattern.setdefault("metrics", {})["quotation_count"] = len(quotation_events)
    # Part 5.F — no field in quote_log.json (or anywhere in the data model)
    # links a quotation to a resulting sale; never invented.
    pattern["metrics"]["quotation_to_sale_linkage"] = STATUS_UNAVAILABLE
    return pattern


def purchase_frequency_recency(timeline: list[dict[str, Any]], canonical_customer_id: str) -> dict[str, Any]:
    sales_events = [e for e in timeline if e.get("event_type") == "SALE" and e.get("event_date")]
    if not sales_events:
        return build_pattern_record(
            pattern_type="CUSTOMER_PURCHASE_FREQUENCY_RECENCY", scope=SCOPE, canonical_customer_id=canonical_customer_id,
            status=STATUS_NO_DATA, summary="No dated sales found for this customer.",
            metrics={}, period=None, evidence_count=0, source_categories=[],
        )
    dates = sorted(e["event_date"] for e in sales_events)
    last_date = dates[-1]
    days_since_last = (date.today() - date.fromisoformat(last_date[:10])).days
    metrics: dict[str, Any] = {
        "purchase_count": len(sales_events),
        "last_observed_purchase_date": last_date,
        "days_since_last_observed_purchase": days_since_last,
    }
    if len(dates) >= 2:
        parsed = [date.fromisoformat(d[:10]) for d in dates]
        intervals = [(b - a).days for a, b in zip(parsed, parsed[1:])]
        metrics["average_interval_between_purchases_days"] = round(sum(intervals) / len(intervals), 1)
    summary = f"{len(sales_events)} observed purchase(s); last observed {last_date} ({days_since_last} day(s) ago)."
    return build_pattern_record(
        pattern_type="CUSTOMER_PURCHASE_FREQUENCY_RECENCY", scope=SCOPE, canonical_customer_id=canonical_customer_id,
        status=STATUS_OBSERVED, summary=summary, metrics=metrics, period=None,
        evidence_count=len(sales_events), source_categories=_sources(sales_events),
    )


def product_affinity(products_purchased: list[dict[str, Any]], canonical_customer_id: str) -> dict[str, Any]:
    """Wraps agent_core.customer_identity.customer_360's own
    products_purchased computation — zero new aggregation logic, per Part 6
    ('do not duplicate existing calculations')."""
    if not products_purchased:
        return build_pattern_record(
            pattern_type="CUSTOMER_PRODUCT_AFFINITY", scope=SCOPE, canonical_customer_id=canonical_customer_id,
            status=STATUS_NO_DATA, summary="No product-bearing sales/invoice records found for this customer.",
            metrics={}, period=None, evidence_count=0, source_categories=[],
        )
    top = products_purchased[0]
    summary = f"{len(products_purchased)} distinct product(s) purchased; most frequent: {top['product']} ({top['purchase_count']} purchase(s))."
    return build_pattern_record(
        pattern_type="CUSTOMER_PRODUCT_AFFINITY", scope=SCOPE, canonical_customer_id=canonical_customer_id,
        status=STATUS_OBSERVED, summary=summary,
        metrics={"products": products_purchased, "distinct_product_count": len(products_purchased)},
        period=None, evidence_count=sum(p["purchase_count"] for p in products_purchased),
        source_categories=["sales_data.xlsx", "billing_data.xlsx"],
    )


def generate_customer_patterns(canonical_customer_id: str, store: CustomerIdentityStore | None = None) -> dict[str, Any]:
    store = store or get_customer_identity_store()
    record = store.get_canonical(canonical_customer_id)
    if record is None:
        return {
            "status": "NOT_FOUND",
            "canonical_customer_id": canonical_customer_id,
            "reason": (
                "No VERIFIED canonical customer exists with this id. Pattern Intelligence never "
                "attaches customer-scoped patterns to a MATCH_REVIEW_REQUIRED, CONFLICT, or "
                "UNMATCHED identity — only a real canonical_customer_id from the identity store."
            ),
            "patterns": [],
        }

    c360 = build_customer_360(canonical_customer_id, store)
    timeline = c360.get("historical_activity_timeline", [])
    products = c360.get("products_purchased", [])
    if products == "NOT_AVAILABLE":
        products = []

    patterns = [
        activity_trend(timeline, canonical_customer_id),
        sales_trend(timeline, canonical_customer_id),
        purchase_frequency_recency(timeline, canonical_customer_id),
        product_affinity(products, canonical_customer_id),
        outstanding_trend(timeline, canonical_customer_id),
        quotation_activity(timeline, canonical_customer_id),
    ]
    for p in patterns:
        p["identity_status"] = "VERIFIED"

    return {
        "status": "OK",
        "canonical_customer_id": canonical_customer_id,
        "display_name": c360.get("identity", {}).get("display_name"),
        "patterns": patterns,
    }

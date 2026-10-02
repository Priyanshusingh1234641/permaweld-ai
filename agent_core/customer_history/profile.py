"""Canonical customer profile — Phase 28.

An ADDITIVE, read-only aggregation over agent_core.customer_history.timeline
— never a persisted duplicate of business data (no new store, nothing that
can drift out of sync with the authoritative Excel/JSON files it reads).
Every metric is computed only when its underlying source actually produced
at least one real event; a metric is omitted entirely rather than reported
as a fabricated 0/None when no source data exists for it.
"""
from __future__ import annotations

from collections import Counter
from typing import Any

from agent_core.customer_history.timeline import build_customer_timeline


def _dates(events: list[dict[str, Any]]) -> list[str]:
    return sorted(e["event_date"] for e in events if e.get("event_date"))


def compute_display_name(timeline: list[dict[str, Any]]) -> str | None:
    for event in timeline:
        if event.get("raw_name"):
            return event["raw_name"]
    return None


def compute_source_records(timeline: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_source = Counter(e["source"] for e in timeline)
    return [{"source": s, "count": c} for s, c in sorted(by_source.items())]


def compute_product_relationship(timeline: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Phase 29 Part 3 (PRODUCT RELATIONSHIP) — real product names already
    present on SALE/INVOICE events (sales_data.xlsx / billing_data.xlsx both
    carry a `product` column). Frequency and quantity are only ever summed
    from rows that actually named a product; a source with no product field
    (e.g. quotations, tenders) contributes nothing here rather than a
    fabricated entry. Returns [] — not NOT_AVAILABLE — when no product-bearing
    event exists, since an empty list is itself a real, honest answer."""
    by_product: dict[str, dict[str, Any]] = {}
    for event in timeline:
        product = event.get("product")
        if not product or event.get("event_type") not in ("SALE", "INVOICE"):
            continue
        entry = by_product.setdefault(product, {"product": product, "purchase_count": 0, "total_quantity": 0.0, "total_amount": 0.0})
        entry["purchase_count"] += 1
        if event.get("quantity"):
            entry["total_quantity"] += event["quantity"]
        if event.get("amount"):
            entry["total_amount"] += event["amount"]
    for entry in by_product.values():
        entry["total_quantity"] = round(entry["total_quantity"], 2)
        entry["total_amount"] = round(entry["total_amount"], 2)
    return sorted(by_product.values(), key=lambda e: e["purchase_count"], reverse=True)


def compute_metrics_from_timeline(timeline: list[dict[str, Any]]) -> dict[str, Any]:
    """Phase 28 — extracted so agent_core.customer_identity.customer_360 can
    compute the SAME metrics over a merged (canonical + verified aliases)
    timeline without duplicating this logic. Behavior is unchanged from the
    original build_customer_profile() implementation."""
    metrics: dict[str, Any] = {}

    sales = [e for e in timeline if e["event_type"] in ("SALE",)]
    if sales:
        metrics["total_sales"] = round(sum(e["amount"] or 0 for e in sales), 2)
        metrics["sales_count"] = len(sales)
        sale_dates = _dates(sales)
        if sale_dates:
            metrics["last_sale_date"] = sale_dates[-1]

    invoices = [e for e in timeline if e["event_type"] == "INVOICE"]
    if invoices:
        metrics["total_invoiced"] = round(sum(e["amount"] or 0 for e in invoices), 2)
        metrics["invoice_count"] = len(invoices)

    outstanding = [e for e in timeline if e["event_type"] == "OUTSTANDING_OBSERVATION"]
    if outstanding:
        # Most recent observation only — these are point-in-time balance
        # snapshots, not additive transactions; summing every historical
        # observation would double-count the same bill across syncs.
        metrics["outstanding_amount"] = round(outstanding[-1]["amount"] or 0, 2)
        metrics["outstanding_observation_count"] = len(outstanding)

    quotations = [e for e in timeline if e["event_type"] == "QUOTATION"]
    if quotations:
        metrics["quotation_count"] = len(quotations)
        metrics["quotation_value_total"] = round(sum(e["amount"] or 0 for e in quotations), 2)
        q_dates = _dates(quotations)
        if q_dates:
            metrics["last_quotation_date"] = q_dates[-1]

    tenders = [e for e in timeline if e["event_type"] == "TENDER"]
    if tenders:
        metrics["tender_count"] = len(tenders)

    visits = [e for e in timeline if e["event_type"] == "VISIT"]
    if visits:
        metrics["visit_count"] = len(visits)
        v_dates = _dates(visits)
        if v_dates:
            metrics["last_visit_date"] = v_dates[-1]

    purchases = [e for e in timeline if e["event_type"] == "PURCHASE"]
    if purchases:
        metrics["total_purchases"] = round(sum(e["amount"] or 0 for e in purchases), 2)
        metrics["purchase_count"] = len(purchases)

    return metrics


def classify_customer_activity(timeline: list[dict[str, Any]], *, as_of_date: str | None = None) -> dict[str, Any]:
    """Phase 65 — Customer Intelligence. Classifies a VERIFIED customer's
    recent real SALE activity from the SAME merged timeline
    compute_metrics_from_timeline() already uses — no new data source, no
    invented activity.

    Inactivity: DEFAULT_THRESHOLDS.CUSTOMER_INACTIVITY_DAYS (documented,
    tunable) days with no recorded sale -> INACTIVE, otherwise ACTIVE. A
    customer with no sale events at all is DATA_NOT_AVAILABLE, never
    guessed as either.

    Purchasing-frequency trend: reuses the exact same
    DISPATCH_TREND_MIN_EVENTS / DISPATCH_TREND_CHANGE_PERCENT thresholds
    agent_core.stock_intelligence.dispatch_trends already uses for product
    dispatch trends, and the identical split-the-available-window-at-its-
    midpoint / compare-the-two-halves method — the same "is there enough
    evidence to call this a trend, and how much change counts as real"
    question, just asked of customer sale-event dates instead of product
    dispatch dates. A customer with too few distinct sale dates is
    DATA_NOT_AVAILABLE, never guessed."""
    from datetime import date as date_cls

    from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS

    as_of = date_cls.fromisoformat(as_of_date) if as_of_date else date_cls.today()
    sales = [e for e in timeline if e.get("event_type") == "SALE" and e.get("event_date")]
    sale_dates = sorted(date_cls.fromisoformat(e["event_date"]) for e in sales)

    if not sale_dates:
        return {
            "status": "DATA_NOT_AVAILABLE",
            "reason": "No recorded sale events exist for this customer.",
            "last_sale_date": None,
            "days_since_last_sale": None,
            "inactivity_threshold_days": DEFAULT_THRESHOLDS.CUSTOMER_INACTIVITY_DAYS,
            "purchasing_trend": {"status": "DATA_NOT_AVAILABLE", "reason": "No recorded sale events exist for this customer."},
        }

    last_sale = sale_dates[-1]
    days_since_last_sale = (as_of - last_sale).days
    inactivity_threshold = DEFAULT_THRESHOLDS.CUSTOMER_INACTIVITY_DAYS
    activity_status = "INACTIVE" if days_since_last_sale >= inactivity_threshold else "ACTIVE"

    min_events = DEFAULT_THRESHOLDS.DISPATCH_TREND_MIN_EVENTS
    change_pct = DEFAULT_THRESHOLDS.DISPATCH_TREND_CHANGE_PERCENT
    distinct_dates = sorted(set(sale_dates))
    if len(distinct_dates) < min_events:
        purchasing_trend: dict[str, Any] = {
            "status": "DATA_NOT_AVAILABLE",
            "reason": f"Only {len(distinct_dates)} distinct recorded sale date(s) — below the {min_events}-event confidence floor for calling a trend.",
        }
    else:
        date_min, date_max = sale_dates[0], sale_dates[-1]
        midpoint = date_min + (date_max - date_min) / 2
        earlier_half = sum(1 for d in sale_dates if d <= midpoint)
        recent_half = sum(1 for d in sale_dates if d > midpoint)
        if earlier_half <= 0:
            trend = "INCREASING" if recent_half > 0 else "STEADY"
        else:
            pct_change = ((recent_half - earlier_half) / earlier_half) * 100
            trend = "INCREASING" if pct_change >= change_pct else "DECREASING" if pct_change <= -change_pct else "STEADY"
        purchasing_trend = {
            "status": "OBSERVED",
            "trend": trend,
            "earlier_half_order_count": earlier_half,
            "recent_half_order_count": recent_half,
            "distinct_sale_dates": len(distinct_dates),
            "window": f"{date_min.isoformat()} to {date_max.isoformat()}",
            "method": f"Available sale-date window split at its midpoint; a {change_pct:.0f}%+ change in order count between halves is INCREASING/DECREASING, otherwise STEADY.",
        }

    return {
        "status": activity_status,
        "last_sale_date": last_sale.isoformat(),
        "days_since_last_sale": days_since_last_sale,
        "inactivity_threshold_days": inactivity_threshold,
        "purchasing_trend": purchasing_trend,
    }


def _completeness_note(metrics: dict[str, Any]) -> str:
    missing = []
    if "sales_count" not in metrics:
        missing.append("no sales history found")
    if "outstanding_amount" not in metrics:
        missing.append("no outstanding balance found")
    if "quotation_count" not in metrics:
        missing.append("no quotation history found")
    if "visit_count" not in metrics:
        missing.append("no visit history found (client_visits.xlsx may not exist)")
    return "; ".join(missing) if missing else "All connected sources returned at least one record."


def build_customer_profile(customer_key: str | None) -> dict[str, Any]:
    """Returns an additive profile keyed by the canonical customer_key.
    Contains ONLY metrics whose underlying event type produced real rows —
    no invented zeros for sources with no data."""
    if not customer_key:
        return {
            "customer_key": None,
            "display_name": None,
            "first_seen": None,
            "last_seen": None,
            "source_records": [],
            "metrics": {},
            "products_purchased": [],
            "data_completeness_note": "No customer_key could be derived (blank/invalid name) — no profile can be built.",
        }

    timeline = build_customer_timeline(customer_key)
    all_dates = _dates(timeline)
    metrics = compute_metrics_from_timeline(timeline)

    return {
        "customer_key": customer_key,
        "display_name": compute_display_name(timeline),
        "first_seen": all_dates[0] if all_dates else None,
        "last_seen": all_dates[-1] if all_dates else None,
        "source_records": compute_source_records(timeline),
        "metrics": metrics,
        "products_purchased": compute_product_relationship(timeline),
        "data_completeness_note": _completeness_note(metrics),
    }

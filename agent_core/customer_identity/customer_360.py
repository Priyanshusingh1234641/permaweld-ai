"""Customer 360 — Phase 28. Read-only aggregation keyed by
canonical_customer_id, combining the canonical identity record with
agent_core.customer_history's timeline/metrics across the canonical name
AND every human-verified alias. Never modifies any authoritative source.
Every expected section is present in the output; a section this system
cannot safely compute is the literal string "NOT_AVAILABLE", never an
invented number.
"""
from __future__ import annotations

from typing import Any

from agent_core.customer_history.profile import (
    classify_customer_activity,
    compute_display_name,
    compute_metrics_from_timeline,
    compute_product_relationship,
    compute_source_records,
)
from agent_core.customer_history.timeline import build_customer_timeline
from agent_core.customer_identity.store import CustomerIdentityStore, get_customer_identity_store

NOT_AVAILABLE = "NOT_AVAILABLE"
MAX_RECENT_EVENTS = 10


def build_customer_360(canonical_customer_id: str, store: CustomerIdentityStore | None = None) -> dict[str, Any]:
    store = store or get_customer_identity_store()
    record = store.get_canonical(canonical_customer_id)
    if record is None:
        return {"canonical_customer_id": canonical_customer_id, "status": "NOT_FOUND"}

    keys_to_check = [record.normalized_customer_name] + list(record.aliases)
    merged: list[dict[str, Any]] = []
    seen_dedup_keys: set[tuple] = set()
    for key in keys_to_check:
        for event in build_customer_timeline(key):
            # Dedup only guards against the (unlikely) case where an alias
            # somehow produces the exact same underlying row as another
            # alias — normal operation never hits this since each alias is
            # a distinct name in the source data. Must include product/amount
            # (Phase 29): a single voucher_no legitimately repeats across
            # several real line items (one per product on the same invoice,
            # same date) — keying on source_reference+event_date alone
            # collapsed those distinct real rows into one, silently dropping
            # real sales history. A true cross-alias duplicate still matches
            # on every one of these fields, so this stays a dedup, not a
            # narrowing of what counts as "real".
            dedup_key = (
                event.get("event_type"), event.get("source"), event.get("source_reference"),
                event.get("event_date"), event.get("product"), event.get("amount"), event.get("quantity"),
            )
            if dedup_key in seen_dedup_keys:
                continue
            seen_dedup_keys.add(dedup_key)
            merged.append(event)

    merged.sort(key=lambda e: (0 if e.get("event_date") else 1, e.get("event_date") or "", e.get("source") or "", str(e.get("source_reference") or "")))

    metrics = compute_metrics_from_timeline(merged)
    all_dates = sorted(e["event_date"] for e in merged if e.get("event_date"))

    def metric_or_na(*names: str) -> Any:
        if len(names) == 1:
            return metrics.get(names[0], NOT_AVAILABLE)
        return {n: metrics[n] for n in names if n in metrics} or NOT_AVAILABLE

    return {
        "canonical_customer_id": record.canonical_customer_id,
        "identity": {
            "display_name": record.display_name,
            "normalized_customer_name": record.normalized_customer_name,
            "match_method": record.match_method,
            "match_confidence": record.match_confidence,
        },
        "aliases": record.aliases,
        "first_seen": all_dates[0] if all_dates else record.first_seen or NOT_AVAILABLE,
        "last_seen": all_dates[-1] if all_dates else record.last_seen or NOT_AVAILABLE,
        "source_records": [s.to_dict() for s in record.source_records] or NOT_AVAILABLE,
        "sales_history": metric_or_na("total_sales", "sales_count", "last_sale_date"),
        # Phase 65 — Customer Intelligence: inactivity classification and
        # purchasing-frequency trend, computed from this SAME merged
        # timeline (no new data source). See
        # agent_core.customer_history.profile.classify_customer_activity
        # for the exact, documented thresholds.
        "activity_classification": classify_customer_activity(merged),
        "outstanding_history": metric_or_na("outstanding_amount", "outstanding_observation_count"),
        "quotation_history": metric_or_na("quotation_count", "quotation_value_total", "last_quotation_date"),
        "purchase_relationship": metric_or_na("total_purchases", "purchase_count"),
        # Phase 29 Part 3 — real product names/quantities/amounts from SALE
        # and INVOICE events only; [] (not NOT_AVAILABLE) when genuinely none.
        "products_purchased": compute_product_relationship(merged),
        "visit_history": metric_or_na("visit_count", "last_visit_date"),
        "transaction_counts": {
            "sales": metrics.get("sales_count", 0),
            "invoices": metrics.get("invoice_count", 0),
            "quotations": metrics.get("quotation_count", 0),
            "tenders": metrics.get("tender_count", 0),
            "visits": metrics.get("visit_count", 0),
        },
        "total_records": len(merged),
        "recent_activity": list(reversed(merged))[:MAX_RECENT_EVENTS],
        "historical_activity_timeline": merged,
        "data_completeness_note": _completeness(metrics),
        # Phase 29 — the Customer 360 <-> Learning Intelligence connection:
        # only the canonical_customer_id is stored on a learning record
        # (see agent_core.learning.evidence_store), so this is looked up on
        # read rather than duplicated into every learning record.
        "learning_history": _learning_history(record.canonical_customer_id),
        # Phase 30 — point-in-time observations linked to this customer,
        # by reference only (observation_id/timestamp/evidence_id), never
        # the full feature_payload dump for every observation — a caller
        # that needs one observation's full payload reads it directly via
        # agent_core.learning.observations.ObservationStore.get().
        "point_in_time_observations": _point_in_time_observations(record.canonical_customer_id),
        # Phase 28 (this pass) Part 6 — explicit "what categories does this
        # customer actually have data in" and "how many possible-match
        # candidates are still pending human review against this specific
        # canonical customer" (never silently merged, never hidden).
        "available_categories": sorted({e["event_type"] for e in merged}) or NOT_AVAILABLE,
        "unresolved_reviews": _unresolved_reviews(record.canonical_customer_id, store),
    }


def _unresolved_reviews(canonical_customer_id: str, store: CustomerIdentityStore) -> dict[str, Any]:
    """Possible-match candidates (Tier 4, MATCH_REVIEW_REQUIRED) whose
    best guess points at THIS canonical customer, still awaiting MD
    decision. Never counted as part of this customer's real history —
    listed separately so the "unresolved data count" is visible rather
    than silently absorbed or silently dropped."""
    pending = [r for r in store.list_pending_reviews() if r.matched_canonical_id == canonical_customer_id]
    return {
        "count": len(pending),
        "candidates": [
            {"review_id": r.review_id, "candidate_display_name": r.candidate_display_name, "similarity_score": r.similarity_score}
            for r in pending
        ],
    }


def _learning_history(canonical_customer_id: str) -> dict[str, Any]:
    from agent_core.customer_identity.customer_learning import build_customer_learning_history

    return build_customer_learning_history(canonical_customer_id)


def _point_in_time_observations(canonical_customer_id: str) -> dict[str, Any]:
    from agent_core.learning.observations import get_observation_store

    observations = get_observation_store().list_by_canonical_customer_id(canonical_customer_id)
    return {
        "observation_count": len(observations),
        "observations": [
            {
                "observation_id": o.observation_id,
                "observation_timestamp": o.observation_timestamp,
                "evidence_id": o.evidence_id,
                "source_type": o.source_type,
            }
            for o in observations
        ],
    }


def _completeness(metrics: dict[str, Any]) -> str:
    missing = []
    if "sales_count" not in metrics:
        missing.append("no sales history found across canonical name or verified aliases")
    if "outstanding_amount" not in metrics:
        missing.append("no outstanding balance found")
    if "quotation_count" not in metrics:
        missing.append("no quotation history found")
    if "visit_count" not in metrics:
        missing.append("no visit history found (client_visits.xlsx may not exist)")
    return "; ".join(missing) if missing else "All connected sources returned at least one record."

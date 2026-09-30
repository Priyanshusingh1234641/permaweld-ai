"""Canonical customer resolution service — Phase 28 (identity registry).

The single entry point future ingestion (Phase 27 Tally ingestion, sales
loader, or any other source) should call to resolve a raw customer name
into a canonical_customer_id SAFELY. This is the only place a new canonical
customer record or a new review candidate is ever created — never done
inline by a caller, so the safety rules (never silently merge, always
create deterministically) are enforced in exactly one place.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

from agent_core.customer_history.keys import normalize_customer_name
from agent_core.customer_identity.matcher import CONFLICT, EXACT, REVIEW_REQUIRED, UNMATCHED, match_customer
from agent_core.customer_identity.models import CanonicalCustomerRecord, ReviewCandidate, SourceRecordRef
from agent_core.customer_identity.store import CustomerIdentityStore, get_customer_identity_store


def _new_canonical_id(normalized_name: str) -> str:
    """Deterministic, not random: the SAME normalized name always produces
    the SAME canonical_customer_id, even if called from a different process
    or a different day — so re-ingesting the same customer never creates a
    duplicate canonical identity."""
    digest = hashlib.sha256(normalized_name.encode("utf-8")).hexdigest()[:16]
    return f"cust_{digest}"


def _new_review_id(normalized_name: str, source_system: str) -> str:
    digest = hashlib.sha256(f"{source_system}|{normalized_name}".encode("utf-8")).hexdigest()[:16]
    return f"review_{digest}"


def resolve_or_create_canonical_customer(
    raw_name: str, source_system: str, store: CustomerIdentityStore | None = None
) -> dict[str, Any]:
    """Returns one of:
    {"status": "VERIFIED", "canonical_customer_id": ..., "newly_created": bool}
    {"status": "MATCH_REVIEW_REQUIRED", "review_id": ..., "candidate_canonical_id": ...}
    {"status": "UNMATCHED", "reason": ...}  -- only for a blank/invalid name

    Never merges two existing canonical customers. Never fabricates an
    identity for a blank name."""
    store = store or get_customer_identity_store()
    normalized = normalize_customer_name(raw_name)
    now = datetime.now(timezone.utc).isoformat()

    result = match_customer(raw_name, store)

    if result.status == EXACT:
        record = store.get_canonical(result.canonical_customer_id)
        record.last_seen = now
        existing_source = next((s for s in record.source_records if s.source_system == source_system), None)
        if existing_source is not None:
            existing_source.last_seen = now
        else:
            record.source_records.append(SourceRecordRef(source_system, raw_name, now, now))
        record.history.append({"event": "source_record_attached", "source_system": source_system, "raw_name": raw_name, "timestamp": now})
        store.save_canonical(record)
        return {"status": "VERIFIED", "canonical_customer_id": record.canonical_customer_id, "newly_created": False, "match_method": record.match_method}

    if result.status in (REVIEW_REQUIRED, CONFLICT):
        existing_review = store.find_pending_review(normalized, source_system)
        if existing_review is not None:
            return {
                "status": existing_review.status if existing_review.status != "REVIEW_REQUIRED" else result.status,
                "review_id": existing_review.review_id,
                "candidate_canonical_id": existing_review.matched_canonical_id,
                "conflicting_candidate_id": existing_review.conflicting_canonical_id,
            }
        review_id = _new_review_id(normalized, source_system)
        review = ReviewCandidate(
            review_id=review_id,
            candidate_display_name=raw_name,
            candidate_normalized_name=normalized,
            source_system=source_system,
            matched_canonical_id=result.candidate_canonical_id,
            similarity_score=result.confidence,
            status="REVIEW_REQUIRED",
            created_at=now,
            conflicting_canonical_id=result.conflicting_candidate_id,
            history=[{"event": "created", "timestamp": now, "reason": result.reason}],
        )
        store.save_review(review)
        return {
            "status": result.status,  # "MATCH_REVIEW_REQUIRED" or "CONFLICT"
            "review_id": review_id,
            "candidate_canonical_id": result.candidate_canonical_id,
            "conflicting_candidate_id": result.conflicting_candidate_id,
        }

    # UNMATCHED
    if not normalized:
        return {"status": "UNMATCHED", "reason": result.reason}

    # Genuinely new — safe to create, since nothing is being merged.
    canonical_id = _new_canonical_id(normalized)
    record = CanonicalCustomerRecord(
        canonical_customer_id=canonical_id,
        display_name=raw_name,
        normalized_customer_name=normalized,
        aliases=[],
        source_records=[SourceRecordRef(source_system, raw_name, now, now)],
        first_seen=now,
        last_seen=now,
        match_method="NEW",
        match_confidence=1.0,
        history=[{"event": "created", "source_system": source_system, "raw_name": raw_name, "timestamp": now}],
    )
    store.save_canonical(record)
    return {"status": "VERIFIED", "canonical_customer_id": canonical_id, "newly_created": True, "match_method": "NEW"}

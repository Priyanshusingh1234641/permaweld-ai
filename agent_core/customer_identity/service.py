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
        # Customer-identity mapping fix, 2026-12-13.
        #
        # This branch used to return NO canonical_customer_id, and the
        # ingestion caller (agent_core/tally_history/ingestion.py) writes
        # whatever comes back onto the voucher — so a party awaiting
        # review got `canonical_customer_id = None`, permanently.
        #
        # That conflated two different things: "we are not sure this is
        # the SAME customer as X" (true, and the review queue is the
        # right answer) with "this party has no identity" (false — it is
        # a real party on a real invoice). The consequence was not a
        # missing merge but a missing CUSTOMER: 557 of 1,678 sales
        # vouchers, Rs 9.5 crore of sales, invisible to every
        # customer-level question. HINDALCO INDUSTRIES LTD. was reported
        # as a lost customer while actively buying, purely because of it.
        #
        # So an ambiguous party now gets its OWN canonical identity,
        # created the same deterministic way a genuinely-new one is —
        # and the review candidate is still raised, unresolved, so a
        # human can merge it into the candidate later. Nothing is
        # auto-merged: this creates a SEPARATE identity, it never adopts
        # `result.candidate_canonical_id`. The worst case is one extra
        # canonical record for a customer that turns out to be a
        # duplicate, which the review queue exists to fix and which is
        # strictly better than the figure vanishing.
        existing_review = store.find_pending_review(normalized, source_system)
        if existing_review is None:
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
        else:
            review_id = existing_review.review_id

        provisional = _get_or_create_own_identity(raw_name, normalized, source_system, store, now, result.reason)
        return {
            "status": result.status,  # "MATCH_REVIEW_REQUIRED" or "CONFLICT" — unchanged
            "review_id": review_id,
            "candidate_canonical_id": result.candidate_canonical_id,
            "conflicting_candidate_id": result.conflicting_candidate_id,
            # New: this party's OWN id, never the candidate's. Callers
            # that only looked at `status` are unaffected.
            "canonical_customer_id": provisional.canonical_customer_id,
            "identity_pending_review": True,
        }

    # UNMATCHED
    if not normalized:
        return {"status": "UNMATCHED", "reason": result.reason}

    # Genuinely new — safe to create, since nothing is being merged.
    record = _get_or_create_own_identity(raw_name, normalized, source_system, store, now, "no existing canonical customer resembles this name")
    return {"status": "VERIFIED", "canonical_customer_id": record.canonical_customer_id, "newly_created": True, "match_method": record.match_method}


def _get_or_create_own_identity(
    raw_name: str,
    normalized: str,
    source_system: str,
    store: CustomerIdentityStore,
    now: str,
    reason: str,
) -> CanonicalCustomerRecord:
    """This party's OWN canonical record, created if it does not exist.

    Shared by the genuinely-new path and the pending-review path, so both
    create an identity exactly the same deterministic way — the id is
    derived from the normalized name (see _new_canonical_id), so the same
    party always lands on the same id no matter which path reached it, or
    how many times ingestion re-runs.

    NEVER merges: it only ever creates or returns the record whose id IS
    this name's own hash. It cannot return some other customer's record.
    """
    canonical_id = _new_canonical_id(normalized)
    existing = store.get_canonical(canonical_id)
    if existing is not None:
        existing.last_seen = now
        if not any(s.source_system == source_system for s in existing.source_records):
            existing.source_records.append(SourceRecordRef(source_system, raw_name, now, now))
        store.save_canonical(existing)
        return existing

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
        history=[{"event": "created", "source_system": source_system, "raw_name": raw_name, "timestamp": now, "reason": reason}],
    )
    store.save_canonical(record)
    return record

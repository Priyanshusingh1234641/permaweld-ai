"""Human verification of uncertain customer matches — Phase 28.

Reuses the EXISTING MD authorization architecture
(agent_core.approval.approval_rules.APPROVER_ROLES, already the sole
"genuine operational authority" role per APPROVAL_ARCHITECTURE_AUDIT.md and
already used by agent_core.operations.kill_switch for the identical
purpose) rather than inventing a new permission concept. This is
defense-in-depth alongside the Express-layer requireRole("md") gate, not a
replacement for it.

Every resolution is append-only: a review's `history` list records every
decision ever made about it, and REJECTING a review never deletes the
review itself — it is marked REJECTED with a timestamp and reviewer,
permanently.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from agent_core.approval.approval_rules import APPROVER_ROLES
from agent_core.customer_identity.models import CanonicalCustomerRecord, SourceRecordRef
from agent_core.customer_identity.service import _new_canonical_id
from agent_core.customer_identity.store import CustomerIdentityStore, get_customer_identity_store


class UnauthorizedIdentityReviewError(Exception):
    pass


def list_pending_reviews(store: CustomerIdentityStore | None = None) -> list[dict[str, Any]]:
    store = store or get_customer_identity_store()
    return [r.to_dict() for r in store.list_pending_reviews()]


def resolve_review(
    review_id: str,
    decision: str,
    username: str,
    role: str,
    note: str | None = None,
    store: CustomerIdentityStore | None = None,
    target_canonical_customer_id: str | None = None,
) -> dict[str, Any]:
    """decision must be "VERIFIED" (the candidate IS the same customer —
    added as a verified alias) or "REJECTED" (the candidate is a genuinely
    different customer — gets its own new canonical identity, never forced
    into a guessed match). Raises UnauthorizedIdentityReviewError for any
    role outside APPROVER_ROLES, exactly mirroring kill_switch.py's own
    enforcement pattern.

    `target_canonical_customer_id` (added this pass, for CONFLICT reviews
    only): when a review has TWO plausible candidates
    (matched_canonical_id and conflicting_canonical_id), the reviewer must
    say which one is actually correct — it must equal one of those two, or
    be omitted entirely for an ordinary (single-candidate) review, where
    matched_canonical_id remains the only option, unchanged from before
    this pass."""
    if role not in APPROVER_ROLES:
        raise UnauthorizedIdentityReviewError(f"role {role!r} does not have operational authority to resolve customer identity reviews")
    if decision not in ("VERIFIED", "REJECTED"):
        raise ValueError(f"Invalid decision: {decision!r}")

    store = store or get_customer_identity_store()
    review = store.get_review(review_id)
    if review is None:
        raise KeyError(f"Unknown review_id: {review_id}")
    if review.status != "REVIEW_REQUIRED":
        raise ValueError(f"Review {review_id} is already resolved (status={review.status!r}) — resolutions are permanent and auditable, not reversible by re-calling this function")

    now = datetime.now(timezone.utc).isoformat()

    if decision == "VERIFIED":
        chosen_id = target_canonical_customer_id or review.matched_canonical_id
        valid_choices = {c for c in (review.matched_canonical_id, review.conflicting_canonical_id) if c}
        if target_canonical_customer_id is not None and target_canonical_customer_id not in valid_choices:
            raise ValueError(f"target_canonical_customer_id {target_canonical_customer_id!r} must be one of this review's own candidates: {sorted(valid_choices)}")
        if not chosen_id:
            raise ValueError("Cannot VERIFY a review with no candidate canonical customer — reject it instead if it should become a new customer")
        canonical = store.get_canonical(chosen_id)
        if canonical is None:
            raise KeyError(f"Matched canonical customer {chosen_id!r} no longer exists")
        if review.candidate_normalized_name not in canonical.aliases:
            canonical.aliases.append(review.candidate_normalized_name)
        canonical.source_records.append(SourceRecordRef(review.source_system, review.candidate_display_name, now, now))
        canonical.last_seen = now
        canonical.history.append({
            "event": "alias_verified", "alias": review.candidate_normalized_name, "review_id": review_id,
            "verified_by": username, "role": role, "note": note, "timestamp": now,
        })
        store.save_canonical(canonical)

        # Customer-identity mapping fix, 2026-12-13. Since that change, a
        # party awaiting review ALSO holds its own provisional canonical
        # record (see service.py's _get_or_create_own_identity — it exists
        # so the party's vouchers are not left with no customer at all
        # while the review is pending). Approving the merge has to retire
        # it, or the store would end up with two live records claiming the
        # same normalized name: this one by its own name, and `canonical`
        # by the alias just added. find_by_normalized_name_or_alias()
        # would then return whichever it happened to iterate first.
        #
        # Retired the same way the migration retires an orthographic
        # duplicate — marked merged_into, never deleted, so any voucher
        # already filed under the provisional id still resolves.
        provisional_id = _new_canonical_id(review.candidate_normalized_name)
        provisional = store.get_canonical(provisional_id)
        if provisional is not None and provisional.canonical_customer_id != canonical.canonical_customer_id:
            provisional.merged_into = canonical.canonical_customer_id
            provisional.history.append({
                "event": "merged_into", "survivor_canonical_id": canonical.canonical_customer_id,
                "review_id": review_id, "verified_by": username, "role": role, "timestamp": now,
                "reason": "human verified this party is the same customer as the matched candidate",
            })
            store.save_canonical(provisional)

        resolution_canonical_id = canonical.canonical_customer_id
    else:  # REJECTED — genuinely a different customer, keeps its own identity
        new_id = _new_canonical_id(review.candidate_normalized_name)
        # Customer-identity mapping fix, 2026-12-13 — this used to build
        # a fresh record and save it unconditionally. Since that change
        # the party usually ALREADY has this exact record (same
        # deterministic id, created when its first voucher was ingested),
        # carrying real accumulated source_records and history that an
        # unconditional overwrite would silently discard. Rejecting a
        # review confirms that identity rather than creating one.
        existing = store.get_canonical(new_id)
        if existing is not None:
            existing.last_seen = now
            existing.merged_into = None  # a rejected review means it stays its own customer
            existing.history.append({
                "event": "confirmed_separate_by_rejected_review", "review_id": review_id,
                "rejected_by": username, "role": role, "note": note, "timestamp": now,
            })
            store.save_canonical(existing)
        else:
            new_record = CanonicalCustomerRecord(
                canonical_customer_id=new_id,
                display_name=review.candidate_display_name,
                normalized_customer_name=review.candidate_normalized_name,
                aliases=[],
                source_records=[SourceRecordRef(review.source_system, review.candidate_display_name, now, now)],
                first_seen=now,
                last_seen=now,
                match_method="NEW",
                match_confidence=1.0,
                history=[{
                    "event": "created_from_rejected_review", "review_id": review_id,
                    "rejected_by": username, "role": role, "note": note, "timestamp": now,
                }],
            )
            store.save_canonical(new_record)
        resolution_canonical_id = new_id

    review.status = decision
    review.resolved_at = now
    review.resolved_by = username
    review.resolution_note = note
    review.resolution_canonical_id = resolution_canonical_id
    review.history.append({"event": "resolved", "decision": decision, "resolved_by": username, "role": role, "timestamp": now})
    store.save_review(review)

    return review.to_dict()

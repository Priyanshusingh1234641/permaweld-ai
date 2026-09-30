"""Recommendation Tracker — Phase 23, Part C.

Consumes the output of the EXISTING, unmodified
`fastapi_service.services.daily_summary.build_recommendation_feed()` —
no recommendation logic is duplicated or recomputed here. This module
only assigns each recommendation a stable identity (via
evidence_store.make_evidence_id) and tracks real feedback events against
it: NEW (the implicit default) -> VIEWED -> ACCEPTED / REJECTED.

No state is ever inferred. VIEWED is only ever set by a real call from the
`/recommendations` page actually loading; ACCEPTED/REJECTED only by a real
user clicking a real button. Nothing here assumes acceptance, infers
success, or silently manufactures an outcome — that is Part D's job, and
only once real outcome evidence exists (see outcome_tracker.py).
"""
from __future__ import annotations

from typing import Any

from agent_core.learning.evidence_store import (
    ACCEPTED,
    CUSTOMER_SCOPED,
    GENERIC,
    REJECTED,
    UNRESOLVED,
    VALID_MANUAL_OUTCOME_STATUSES,
    VIEWED,
    LearningEvidenceRecord,
    get_evidence_store,
    make_evidence_id,
)

EVIDENCE_TYPE = "recommendation"


def _category_from_related_page(related_page: str | None) -> str | None:
    if not related_page:
        return None
    return related_page.strip("/") or None


def _resolve_customer_scope(item: dict[str, Any]) -> tuple[str | None, str]:
    """Phase 29 — resolves identity ONLY when the source item carries a
    real, structured `customer_name` field (never parsed from
    `recommendation`/`why` text). Returns (canonical_customer_id,
    customer_scope_status). Reuses the EXISTING canonical identity service
    — no matching logic is duplicated here. A MATCH_REVIEW_REQUIRED result
    is honestly reported as UNRESOLVED, never silently promoted."""
    customer_name = item.get("customer_name")
    if not customer_name:
        return None, GENERIC

    from agent_core.customer_identity.service import resolve_or_create_canonical_customer

    result = resolve_or_create_canonical_customer(customer_name, source_system=item.get("source", "recommendation_feed"))
    if result["status"] == "VERIFIED":
        return result["canonical_customer_id"], CUSTOMER_SCOPED
    # MATCH_REVIEW_REQUIRED or a blank-name UNMATCHED edge case — never a guess.
    return None, UNRESOLVED


def _feature_payload(item: dict[str, Any]) -> dict[str, Any]:
    """Phase 30 — the bounded, real snapshot of what justified this
    recommendation. Uses item["feature_snapshot"] when the source
    genuinely provided one (see daily_summary.py's per-customer item);
    otherwise falls back to the item's own real why/severity/data_quality
    fields — still real, never fabricated, just less structured."""
    payload: dict[str, Any] = {
        "why": item.get("why"),
        "severity": item.get("severity"),
        "data_quality": item.get("data_quality"),
    }
    if item.get("feature_snapshot"):
        payload["feature_snapshot"] = item["feature_snapshot"]
    return payload


def record_recommendation_evidence(recommendation_feed: list[dict[str, Any]]) -> dict[str, Any]:
    """Upserts one evidence record per real recommendation currently in
    the feed. Returns a small summary, never the recommendations
    themselves (those already have an authoritative home: the
    Recommendation Feed API). Phase 29: additionally classifies each
    record's customer scope and attaches canonical_customer_id only when
    genuinely resolved — see _resolve_customer_scope(). Phase 30:
    additionally captures an immutable point-in-time observation per item
    — see agent_core.learning.observations."""
    store = get_evidence_store()
    recorded = 0
    observations_captured = 0
    for item in recommendation_feed:
        summary = item.get("recommendation")
        source = item.get("source")
        if not summary or not source:
            continue  # never record evidence for a malformed/incomplete item
        canonical_customer_id, scope_status = _resolve_customer_scope(item)

        # Phase 30 — capture the point-in-time observation BEFORE touching
        # the evidence record, not after. evidence_id is deterministic
        # (a pure hash of type/source/summary — no need to wait for the
        # evidence record to exist), so this ordering is safe and, more
        # importantly, correct: it guarantees observation_timestamp is
        # provably earlier than (or equal to) the evidence's own
        # first/last_observed_at, matching real causality ("the data was
        # observed, THEN the recommendation was (re)confirmed") — never
        # the reverse, which would make every fresh observation on a
        # recurring recommendation look like impossible future leakage.
        evidence_id = make_evidence_id(EVIDENCE_TYPE, source, summary)
        from agent_core.learning.observations import get_observation_store

        _, was_new = get_observation_store().record_observation(
            evidence_id=evidence_id,
            canonical_customer_id=canonical_customer_id,
            customer_scope_status=scope_status,
            source_type=source,
            feature_payload=_feature_payload(item),
        )
        if was_new:
            observations_captured += 1

        record = store.record_observation(
            evidence_type=EVIDENCE_TYPE,
            source=source,
            summary=summary,
            data_quality=item.get("data_quality", "DATA NOT AVAILABLE"),
            category=_category_from_related_page(item.get("related_page")),
            severity=item.get("severity"),
        )
        if (record.canonical_customer_id, record.customer_scope_status) != (canonical_customer_id, scope_status):
            store.set_canonical_customer_id(record.evidence_id, canonical_customer_id, scope_status)
        recorded += 1
    return {
        "recommendations_observed": recorded,
        "total_recommendation_evidence": len(store.list_all(EVIDENCE_TYPE)),
        "observations_captured": observations_captured,
    }


class UnknownEvidenceError(Exception):
    pass


class OutcomeAlreadyRecordedError(Exception):
    """Phase 36A, Part 11 — raised by record_manual_outcome() (this
    module's wrapper, not evidence_store.py's own lower-level method,
    which correction flows already rely on unchanged) when the evidence
    already has a real, terminal human-recorded outcome and the caller did
    not explicitly confirm a correction. Carries the existing outcome so a
    caller can show it to the MD rather than silently overwriting it."""

    def __init__(self, record: LearningEvidenceRecord) -> None:
        self.evidence_id = record.evidence_id
        self.existing_outcome_status = record.outcome_status
        self.existing_recorded_by = record.outcome_recorded_by
        self.existing_timestamp = record.outcome_checked_at
        self.existing_note = record.outcome_note
        super().__init__(
            f"evidence_id {record.evidence_id!r} already has a human-recorded outcome "
            f"({record.outcome_status!r}, by {record.outcome_recorded_by!r}) — not overwritten without explicit confirmation"
        )


def mark_viewed(evidence_id: str, username: str, role: str) -> LearningEvidenceRecord:
    store = get_evidence_store()
    if store.get(evidence_id) is None:
        raise UnknownEvidenceError(f"Unknown evidence_id: {evidence_id}")
    # Never regress ACCEPTED/REJECTED feedback back to VIEWED — viewing
    # again after a real decision was already made is not new information.
    record = store.get(evidence_id)
    if record.feedback_status in (ACCEPTED, REJECTED):
        return record
    return store.apply_feedback(evidence_id, username, role, VIEWED)


def record_feedback(evidence_id: str, username: str, role: str, decision: str) -> LearningEvidenceRecord:
    if decision not in (ACCEPTED, REJECTED):
        raise ValueError(f"decision must be ACCEPTED or REJECTED, got {decision!r}")
    store = get_evidence_store()
    if store.get(evidence_id) is None:
        raise UnknownEvidenceError(f"Unknown evidence_id: {evidence_id}")
    return store.apply_feedback(evidence_id, username, role, decision)


def list_recommendation_evidence() -> list[LearningEvidenceRecord]:
    return get_evidence_store().list_all(EVIDENCE_TYPE)


def record_manual_outcome(
    evidence_id: str,
    username: str,
    role: str,
    outcome: str,
    explanation: str | None = None,
    *,
    require_explanation: bool = False,
    allow_correction: bool = True,
) -> LearningEvidenceRecord:
    """Phase 24, Step 5 — a real MD user recording what actually happened.
    outcome must be SUCCESS, FAILURE, or INCONCLUSIVE (evidence_store
    validates this) — never inferred from ACCEPTED/REJECTED/time elapsed.

    Phase 36A, Part 5/11 — both new checks are keyword-only and default to
    the EXACT prior behavior (no explanation required, corrections always
    allowed), so every existing caller (tests, other internal callers) is
    completely unaffected. The real MD-facing API (fastapi_service/routers/
    learning.py) opts into the stricter behavior explicitly:
    require_explanation=True (a real outcome must carry a real reason) and
    allow_correction=(the caller's own explicit confirm_correction flag) —
    so a first-time submission always succeeds, but a second submission
    against evidence that already has a real human outcome is rejected
    with OutcomeAlreadyRecordedError unless explicitly confirmed."""
    if outcome not in VALID_MANUAL_OUTCOME_STATUSES:
        raise ValueError(f"outcome must be one of {sorted(VALID_MANUAL_OUTCOME_STATUSES)}, got {outcome!r}")
    store = get_evidence_store()
    record = store.get(evidence_id)
    if record is None:
        raise UnknownEvidenceError(f"Unknown evidence_id: {evidence_id}")
    if require_explanation and not (explanation or "").strip():
        raise ValueError("A short explanation is required to record a real outcome.")
    if not allow_correction and record.outcome_source == "human":
        raise OutcomeAlreadyRecordedError(record)
    return store.record_manual_outcome(evidence_id, username, role, outcome, explanation)

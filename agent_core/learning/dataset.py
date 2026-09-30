"""Recommendation Learning Dataset — Phase 24, Step 6.

A read-only VIEW over the existing evidence store — joins each evidence
record with its own real feedback and outcome via evaluation.py, and
projects exactly the fields Step 6 requires. No new storage, no
recomputation of any business figure, no duplication of an authoritative
calculation: every field here is copied from data the evidence store (or
the original recommendation, already summarized into it) already has.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from agent_core.learning.evaluation import evaluate
from agent_core.learning.evidence_store import CURRENT_SCHEMA_VERSION, LearningEvidenceRecord, get_evidence_store
from agent_core.learning.validator import validate_dataset

TIME_ORDER_VALID = "TIME_ORDER_VALID"
NOT_TRAINING_READY = "NOT_TRAINING_READY"


def _parse_ts(value: str | None):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _point_in_time_status(feature_timestamp: str | None, recommendation_timestamp: str | None, outcome_timestamp: str | None) -> str:
    """Phase 30 — enforces feature_timestamp <= recommendation_timestamp
    <= outcome_timestamp wherever a value exists. Never guesses a missing
    timestamp; missing or out-of-order timestamps both mark the example
    NOT_TRAINING_READY rather than silently including it."""
    if not feature_timestamp:
        return NOT_TRAINING_READY  # no immutable snapshot exists for this example at all

    f = _parse_ts(feature_timestamp)
    r = _parse_ts(recommendation_timestamp)
    if f is None or r is None:
        return NOT_TRAINING_READY
    if f > r:
        return NOT_TRAINING_READY  # the "feature" was captured after the recommendation — impossible under a correct pipeline
    if outcome_timestamp:
        o = _parse_ts(outcome_timestamp)
        if o is None or o < r:
            return NOT_TRAINING_READY  # outcome before recommendation is impossible; unparseable is untrustworthy
    return TIME_ORDER_VALID


def _one_example(record: LearningEvidenceRecord) -> dict[str, Any]:
    evaluation = evaluate(record)
    from agent_core.learning.observations import get_observation_store

    observations = get_observation_store().list_by_evidence_id(record.evidence_id)
    # Earliest real observation only — the point-in-time feature snapshot
    # this recommendation was actually generated from, never the latest
    # (which could be a later, separate observation of the same evidence).
    feature_timestamp = observations[0].observation_timestamp if observations else None
    point_in_time_status = _point_in_time_status(feature_timestamp, record.first_observed_at, record.outcome_checked_at)
    return {
        "evidence_id": record.evidence_id,
        "source": record.source,
        "category": record.category,
        # Phase 25, Part 5 — recommendation_type, the required export field
        # name; this system has exactly one evidence_type in practice
        # today ("recommendation" — no real prediction/alert/snapshot
        # evidence type is ever fed through this dataset function's
        # default filter), copied verbatim, never relabeled.
        "recommendation_type": record.evidence_type,
        "timestamp": record.first_observed_at,
        "severity": record.severity,
        "data_quality": record.data_quality,
        "recommendation_status": record.feedback_status,
        "feedback_status": record.feedback_status,
        "outcome_status": record.outcome_status,
        "outcome_source": record.outcome_source,
        # Phase 34 — the id of the LATEST outcome_history entry, if any.
        # None for every example whose outcome (if any) predates Phase 34's
        # outcome_id field, or that has no outcome at all — never guessed.
        "outcome_id": record.outcome_history[-1].get("outcome_id") if record.outcome_history else None,
        "evaluation_status": evaluation["status"],
        # The evaluation above is always computed fresh, on read — nothing
        # caches a stale evaluation. Its only real timestamp anchor is
        # when the outcome it's based on was last touched; None when no
        # outcome has ever been checked/recorded, honestly.
        "evaluation_timestamp": record.outcome_checked_at,
        "schema_version": record.schema_version,
        # Phase 28 — None for essentially every existing record (see
        # evidence_store.py's field docstring): copied verbatim, never
        # derived or guessed here. A future training pipeline that wants
        # customer-scoped examples must filter on this being non-None
        # itself, rather than this function inventing one.
        "customer_key": record.customer_key,
        # Phase 29 — the authoritative identity reference. None + GENERIC
        # for portfolio/product-level recommendations (the normal, correct
        # case today); None + UNRESOLVED for a customer-shaped
        # recommendation whose identity is still pending human review;
        # non-None + CUSTOMER_SCOPED only once genuinely resolved. Never
        # backfilled for records that predate Phase 29 (customer_scope_
        # status is None on those, not GENERIC — see evidence_store.py).
        "canonical_customer_id": record.canonical_customer_id,
        "customer_scope_status": record.customer_scope_status,
        # Phase 30 — point-in-time integrity. feature_timestamp is None
        # whenever no immutable observation was ever captured for this
        # evidence (true for every record that predates Phase 30).
        # point_in_time_status is TIME_ORDER_VALID only when
        # feature <= recommendation <= outcome genuinely holds; otherwise
        # NOT_TRAINING_READY — never silently included as trustworthy.
        "feature_timestamp": feature_timestamp,
        "recommendation_timestamp": record.first_observed_at,
        "outcome_timestamp": record.outcome_checked_at,
        "point_in_time_status": point_in_time_status,
    }


def build_learning_dataset(evidence_type: str | None = "recommendation") -> dict[str, Any]:
    store = get_evidence_store()
    records = store.list_all(evidence_type)
    examples = [_one_example(r) for r in records]
    evaluable = sum(1 for e in examples if e["evaluation_status"] not in ("INSUFFICIENT_DATA", "PENDING", "DATA_NOT_AVAILABLE"))
    return {
        "examples": examples,
        "total_examples": len(examples),
        "evaluable_examples": evaluable,
        # Phase 26, Part 9 — export-readiness metadata only, reusing the
        # existing Dataset Quality Validator rather than recomputing
        # quality here. generated_at is the real time of THIS call, not a
        # persisted "last export" timestamp (none exists).
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "schema_version": CURRENT_SCHEMA_VERSION,
        "data_quality_status": validate_dataset(evidence_type)["data_quality_status"],
    }

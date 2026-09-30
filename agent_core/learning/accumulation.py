"""Learning Accumulation & Lifecycle Health — Phase 26, Parts 2 & 4.

Both are pure aggregations over the real, persisted evidence store —
no new storage, no recomputation of any business figure. Every count and
timestamp below is read directly from LearningEvidenceRecord fields
already written by evidence_store.py/recommendation_tracker.py — nothing
here is inferred or invented. A missing timestamp is reported as the
literal string "DATA_NOT_AVAILABLE", never a fabricated date.
"""
from __future__ import annotations

from typing import Any

from agent_core.learning.evidence_store import (
    ACCEPTED,
    FAILURE,
    INCONCLUSIVE,
    NEW,
    OBSERVED,
    REJECTED,
    SUCCESS,
    VIEWED,
    get_evidence_store,
)
from agent_core.learning.outcome_tracker import NOT_YET_EVALUABLE, check_outcome

DATA_NOT_AVAILABLE = "DATA_NOT_AVAILABLE"


def _latest(values: list[str]) -> str:
    real = [v for v in values if v]
    return max(real) if real else DATA_NOT_AVAILABLE  # ISO 8601 strings sort chronologically as strings


def _earliest(values: list[str]) -> str:
    real = [v for v in values if v]
    return min(real) if real else DATA_NOT_AVAILABLE


def assess_accumulation_status(evidence_type: str = "recommendation") -> dict[str, Any]:
    records = get_evidence_store().list_all(evidence_type)

    total_feedback_records = sum(len(r.feedback_events) for r in records)
    viewed = [r for r in records if r.feedback_status == VIEWED]
    accepted = [r for r in records if r.feedback_status == ACCEPTED]
    rejected = [r for r in records if r.feedback_status == REJECTED]
    pending = [r for r in records if r.feedback_status == NEW]

    with_outcome = [r for r in records if r.outcome_status is not None]
    evaluable = [r for r in records if check_outcome(r)["status"] not in NOT_YET_EVALUABLE]
    human = [r for r in records if r.outcome_source == "human"]
    automatic = [r for r in records if r.outcome_source == "automatic"]

    all_feedback_timestamps = [e.get("timestamp", "") for r in records for e in r.feedback_events]
    all_outcome_timestamps = [r.outcome_checked_at for r in records if r.outcome_checked_at]

    return {
        "total_evidence_records": len(records),
        "total_feedback_records": total_feedback_records,
        "viewed_records": len(viewed),
        "accepted_records": len(accepted),
        "rejected_records": len(rejected),
        "pending_feedback_records": len(pending),
        "total_outcomes": len(with_outcome),
        "evaluable_records": len(evaluable),
        "human_outcomes": len(human),
        "automatic_outcomes": len(automatic),
        # Phase 34, Part 14 — naming aliases requested by that phase's
        # accumulation-reporting spec; both are already fully derivable
        # from the same real counts above (evaluated == evaluable; pending
        # == decided records that still have no outcome recorded at all).
        "evaluated_outcomes": len(evaluable),
        "pending_outcomes": sum(1 for r in records if r.feedback_status in (ACCEPTED, REJECTED) and r.outcome_status is None),
        "first_evidence_at": _earliest([r.first_observed_at for r in records]),
        "latest_evidence_at": _latest([r.last_observed_at for r in records]),
        "latest_feedback_at": _latest(all_feedback_timestamps),
        "latest_outcome_at": _latest(all_outcome_timestamps),
    }


def assess_lifecycle_health(evidence_type: str = "recommendation") -> dict[str, Any]:
    """Phase 26, Part 4 — recommendation lifecycle counts and outcome-state
    counts are DELIBERATELY returned under separate keys. A record's
    feedback_status (NEW/VIEWED/ACCEPTED/REJECTED) describes whether a
    human acted on the recommendation; its outcome_status (SUCCESS/
    FAILURE/INCONCLUSIVE, only ever human-recorded today) describes what
    actually happened afterward — these are never the same fact and must
    never be merged into one count."""
    records = get_evidence_store().list_all(evidence_type)

    recommendation_lifecycle = {
        NEW: sum(1 for r in records if r.feedback_status == NEW),
        VIEWED: sum(1 for r in records if r.feedback_status == VIEWED),
        ACCEPTED: sum(1 for r in records if r.feedback_status == ACCEPTED),
        REJECTED: sum(1 for r in records if r.feedback_status == REJECTED),
    }
    outcome_states = {
        SUCCESS: sum(1 for r in records if r.outcome_status == SUCCESS),
        FAILURE: sum(1 for r in records if r.outcome_status == FAILURE),
        INCONCLUSIVE: sum(1 for r in records if r.outcome_status == INCONCLUSIVE),
        # Phase 34 — the automatic, non-causal observation status. Kept in
        # this same dict for visibility (Part 14 "outcome diversity") but
        # never implies a SUCCESS/FAILURE verdict — see evaluation.py.
        OBSERVED: sum(1 for r in records if r.outcome_status == OBSERVED),
    }
    return {
        "recommendation_lifecycle": recommendation_lifecycle,
        "outcome_states": outcome_states,
        "total_records": len(records),
    }

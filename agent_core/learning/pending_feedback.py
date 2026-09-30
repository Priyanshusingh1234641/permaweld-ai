"""Pending Feedback Follow-Up — Phase 26, Part 3.

A read-only VIEW over the real evidence store, classifying each record
into an objective, threshold-free lifecycle bucket. No record is ever
automatically rejected, expired, or reinterpreted — this module only
reports the CURRENT real state, exactly as evidence_store.py/
outcome_tracker.py already define it. No "stale after N days" rule is
implemented anywhere here, because none is approved (Phase 13 Q7, still
unanswered) — elapsed time is never used to reclassify a record.
"""
from __future__ import annotations

from typing import Any

from agent_core.learning.evidence_store import ACCEPTED, NEW, REJECTED, VIEWED, LearningEvidenceRecord, get_evidence_store
from agent_core.learning.outcome_tracker import NOT_YET_EVALUABLE, check_outcome

PENDING_FEEDBACK = "PENDING_FEEDBACK"
VIEWED_NO_DECISION = "VIEWED_NO_DECISION"
OUTCOME_PENDING = "OUTCOME_PENDING"
COMPLETE = "COMPLETE"


def _classify_one(record: LearningEvidenceRecord) -> str:
    if record.feedback_status == NEW:
        return PENDING_FEEDBACK
    if record.feedback_status == VIEWED:
        return VIEWED_NO_DECISION
    # ACCEPTED or REJECTED from here — a real decision was made.
    if record.feedback_status in (ACCEPTED, REJECTED):
        if check_outcome(record)["status"] in NOT_YET_EVALUABLE:
            return OUTCOME_PENDING
        return COMPLETE
    # Unreachable with today's VALID_FEEDBACK_STATUSES, but never silently
    # mis-classify an unrecognized value as any of the 4 real states above.
    return PENDING_FEEDBACK


def classify_pending_feedback(evidence_type: str = "recommendation") -> dict[str, Any]:
    records = get_evidence_store().list_all(evidence_type)
    classified = [{"evidence_id": r.evidence_id, "summary": r.summary, "status": _classify_one(r)} for r in records]

    counts = {PENDING_FEEDBACK: 0, VIEWED_NO_DECISION: 0, OUTCOME_PENDING: 0, COMPLETE: 0}
    for item in classified:
        counts[item["status"]] += 1

    return {"records": classified, "counts": counts, "total_records": len(records)}


# ======================================================================
# Phase 36A, Part 4 — MD-facing workflow grouping. A thin regrouping of
# the SAME classify_pending_feedback() states above — no new lifecycle
# logic, no new status is invented for a "recommendation" record. Only
# NOT_SUITABLE_FOR_LEARNING is genuinely new, and it is not invented
# either: Phase 23 already established that evidence_type values other
# than "recommendation" (alert/snapshot/prediction) have no discrete,
# trackable real outcome path in this codebase today (see
# training_readiness.py's predictions/alerts/snapshots always reporting
# NOT_READY/evidence_count 0 in practice) — this just surfaces that same
# real fact for the MD-facing workflow view.
# ======================================================================

NEEDS_DECISION = "NEEDS_DECISION"
WORKFLOW_OUTCOME_PENDING = "OUTCOME_PENDING"
COMPLETED = "COMPLETED"
NOT_SUITABLE_FOR_LEARNING = "NOT_SUITABLE_FOR_LEARNING"

_STATE_TO_WORKFLOW_GROUP = {
    PENDING_FEEDBACK: NEEDS_DECISION,
    VIEWED_NO_DECISION: NEEDS_DECISION,
    OUTCOME_PENDING: WORKFLOW_OUTCOME_PENDING,
    COMPLETE: COMPLETED,
}


def classify_learning_workflow_state() -> dict[str, Any]:
    recommendation_view = classify_pending_feedback("recommendation")
    grouped: dict[str, list[dict[str, Any]]] = {NEEDS_DECISION: [], WORKFLOW_OUTCOME_PENDING: [], COMPLETED: [], NOT_SUITABLE_FOR_LEARNING: []}
    for item in recommendation_view["records"]:
        grouped[_STATE_TO_WORKFLOW_GROUP[item["status"]]].append(item)

    non_recommendation = [r for r in get_evidence_store().list_all() if r.evidence_type != "recommendation"]
    grouped[NOT_SUITABLE_FOR_LEARNING] = [
        {"evidence_id": r.evidence_id, "summary": r.summary, "reason": f"evidence_type {r.evidence_type!r} has no discrete outcome path today"}
        for r in non_recommendation
    ]

    counts = {group: len(items) for group, items in grouped.items()}
    return {"groups": grouped, "counts": counts, "total_records": recommendation_view["total_records"] + len(non_recommendation)}

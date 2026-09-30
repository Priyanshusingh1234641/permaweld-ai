"""Continuous Learning Foundation API — Phase 23.

Thin HTTP layer only — all real logic lives in agent_core.learning.*
(framework-agnostic, independently testable), matching this codebase's
existing convention (outstanding_intelligence.py, alert_acknowledgements.py).

md-only throughout, matching INTELLIGENCE_ROLES (the same gate the
Recommendation Feed itself already uses) — not a new permission.

Read-only with respect to authoritative business data: every endpoint
here either reads the existing daily-summary composition (already-
dispatched, already-authoritative agent output) or writes only to this
module's own isolated learning_evidence.json file. Nothing here touches
Outstanding/Stock/Sales/Quotation data, the Approval Engine, the Kill
Switch, or any scheduler.
"""
from __future__ import annotations

from core import config  # noqa: F401
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agent_core.learning.accumulation import assess_accumulation_status, assess_lifecycle_health
from agent_core.learning.dataset import build_learning_dataset
from agent_core.learning.evidence_store import LearningEvidenceRecord
from agent_core.learning.pending_feedback import classify_pending_feedback
from agent_core.learning.recommendation_tracker import (
    OutcomeAlreadyRecordedError,
    UnknownEvidenceError,
    list_recommendation_evidence,
    mark_viewed,
    record_feedback,
    record_manual_outcome,
    record_recommendation_evidence,
)
from agent_core.learning.training_readiness import assess_training_readiness
from agent_core.learning.validator import validate_dataset

router = APIRouter()


def _require_md(role: str) -> None:
    if role != "md":
        raise HTTPException(status_code=403, detail="Learning Intelligence is available to the 'md' role only")


def _record_to_dict(r: LearningEvidenceRecord) -> dict:
    return r.to_dict()


class RoleOnlyRequest(BaseModel):
    role: str


class CaptureRecommendationsRequest(BaseModel):
    role: str
    triggered_by: str = "manual"


@router.post("/evidence/capture-recommendations")
def capture_recommendations(body: CaptureRecommendationsRequest):
    """Reuses the existing, unmodified daily-summary composition — the
    exact same 4-agent dispatch and recommendation-feed builder the
    Recommendation Feed page and Command Center already call. No
    recommendation logic is duplicated here."""
    _require_md(body.role)

    from routers.agent_core_test import DailySummaryRequest, daily_summary

    summary = daily_summary(DailySummaryRequest(role="md"))
    result = record_recommendation_evidence(summary.get("recommendation_feed", []))
    return result


@router.post("/evidence/list")
def list_evidence(body: RoleOnlyRequest):
    _require_md(body.role)
    return {"evidence": [_record_to_dict(r) for r in list_recommendation_evidence()]}


class RecommendationActionRequest(BaseModel):
    role: str
    username: str


@router.post("/recommendations/{evidence_id}/view")
def view_recommendation(evidence_id: str, body: RecommendationActionRequest):
    _require_md(body.role)
    try:
        record = mark_viewed(evidence_id, body.username, body.role)
    except UnknownEvidenceError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return _record_to_dict(record)


class RecommendationFeedbackRequest(BaseModel):
    role: str
    username: str
    decision: str


@router.post("/recommendations/{evidence_id}/feedback")
def feedback_recommendation(evidence_id: str, body: RecommendationFeedbackRequest):
    _require_md(body.role)
    try:
        record = record_feedback(evidence_id, body.username, body.role, body.decision)
    except UnknownEvidenceError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _record_to_dict(record)


class RecommendationOutcomeRequest(BaseModel):
    role: str
    username: str
    outcome: str
    explanation: str | None = None
    # Phase 36A, Part 11 — defaults False: a first-time outcome submission
    # always succeeds; a SECOND submission against evidence that already
    # has a real human outcome is rejected (409) unless the caller
    # explicitly confirms it is an intentional correction.
    confirm_correction: bool = False


@router.post("/recommendations/{evidence_id}/outcome")
def outcome_recommendation(evidence_id: str, body: RecommendationOutcomeRequest):
    """Phase 24, Step 5 — a real MD user recording what actually
    happened. Never automatic, never inferred from acceptance/rejection.
    Phase 36A: requires a real, non-blank explanation, and refuses to
    silently overwrite an existing terminal human outcome."""
    _require_md(body.role)
    try:
        record = record_manual_outcome(
            evidence_id, body.username, body.role, body.outcome, body.explanation,
            require_explanation=True, allow_correction=body.confirm_correction,
        )
    except UnknownEvidenceError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except OutcomeAlreadyRecordedError as exc:
        raise HTTPException(status_code=409, detail={
            "message": str(exc),
            "existing_outcome_status": exc.existing_outcome_status,
            "existing_recorded_by": exc.existing_recorded_by,
            "existing_timestamp": exc.existing_timestamp,
            "existing_note": exc.existing_note,
        })
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _record_to_dict(record)


@router.post("/dataset")
def dataset(body: RoleOnlyRequest):
    _require_md(body.role)
    return build_learning_dataset()


@router.post("/readiness")
def readiness(body: RoleOnlyRequest):
    _require_md(body.role)
    return assess_training_readiness()


@router.post("/validate")
def validate(body: RoleOnlyRequest):
    """Phase 25, Part 3 — deterministic, read-only Dataset Quality
    Validator. Never modifies the store it inspects."""
    _require_md(body.role)
    return validate_dataset()


@router.post("/operations")
def operations(body: RoleOnlyRequest):
    """Phase 26 — a single bundled, read-only view over the real evidence
    store for Parts 2, 3, and 4 (accumulation, pending feedback follow-up,
    lifecycle health). One endpoint rather than three, since all three are
    cheap pure aggregations over the same store and the frontend always
    needs them together on one page."""
    _require_md(body.role)
    from agent_core.learning.pending_feedback import classify_learning_workflow_state

    return {
        "accumulation": assess_accumulation_status(),
        "pending_feedback": classify_pending_feedback(),
        "lifecycle": assess_lifecycle_health(),
        # Phase 36A — the same pending-feedback data regrouped into the
        # MD-facing workflow vocabulary (NEEDS_DECISION / OUTCOME_PENDING /
        # COMPLETED / NOT_SUITABLE_FOR_LEARNING).
        "workflow_groups": classify_learning_workflow_state(),
    }


@router.post("/point-in-time-status")
def point_in_time_status(body: RoleOnlyRequest):
    """Phase 30 — a single bundled, read-only view over the real
    observation store: leakage validation plus the granular point-in-time
    training-readiness status. Never modifies anything; never claims
    READY_FOR_TRAINING without an approved threshold."""
    _require_md(body.role)
    from agent_core.learning.training_readiness import assess_point_in_time_training_readiness
    from agent_core.learning.validator import validate_observations

    return {
        "observation_validation": validate_observations(),
        "point_in_time_readiness": assess_point_in_time_training_readiness(),
    }


@router.post("/training-eligibility")
def training_eligibility(body: RoleOnlyRequest):
    """Phase 31 — read-only training eligibility gate. Never trains
    anything; always returns TRAINING_NOT_READY today, with exact,
    itemized reasons — no threshold is ever invented here."""
    _require_md(body.role)
    from agent_core.learning.training_eligibility import assess_training_eligibility

    return assess_training_eligibility()


@router.post("/dataset-readiness")
def dataset_readiness(body: RoleOnlyRequest):
    """Phase 35 — the structured training-readiness report: outcome
    quality/diversity, category/customer/temporal coverage, leakage risk,
    dataset fingerprint. Never invents a training threshold — see
    agent_core.learning.dataset_readiness."""
    _require_md(body.role)
    from agent_core.learning.dataset_readiness import build_dataset_readiness_report

    return build_dataset_readiness_report()


@router.post("/training-candidates")
def training_candidates(body: RoleOnlyRequest):
    """Phase 35 — deterministic TRAINING_CANDIDATE export (never
    TRAINED_DATA — no model has been trained). Only includes examples that
    passed the point-in-time leakage check."""
    _require_md(body.role)
    from agent_core.learning.dataset_readiness import build_training_candidate_export

    return build_training_candidate_export()


@router.post("/observations/sweep")
def observations_sweep(body: RoleOnlyRequest):
    """Phase 34 — real automatic outcome observation. Checks every real
    recommendation evidence record for a deterministic, defensible
    automatic signal (see agent_core.learning.automatic_observation) and
    records OBSERVED (never SUCCESS/FAILURE) wherever one genuinely
    exists. Manually triggered, like /evidence/capture-recommendations —
    no new scheduler was introduced for this (see this phase's report)."""
    _require_md(body.role)
    from agent_core.learning.automatic_observation import run_automatic_observation_sweep

    return run_automatic_observation_sweep()


@router.post("/model-registry")
def model_registry(body: RoleOnlyRequest):
    """Phase 31 — read-only view of the model registry. Genuinely empty
    today (no model has ever been trained in this codebase)."""
    _require_md(body.role)
    from dataclasses import asdict

    from agent_core.learning.model_registry import get_model_registry

    registry = get_model_registry()
    versions = registry.list_all()
    active = registry.get_active()
    return {
        "versions": [asdict(v) for v in versions],
        "active_version_id": active.version_id if active else None,
        "total_versions": len(versions),
    }

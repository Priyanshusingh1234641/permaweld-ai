"""Training Eligibility Gate — Phase 31.

Aggregates EVERY existing check (dataset quality, observation leakage,
point-in-time readiness) into one entry point a future training pipeline
would call FIRST, before doing anything else. Contains NO training logic
of any kind — no model is ever fit here, no metric is ever computed here.
Its only job is to answer, honestly: "may a training run even begin?" —
and today, given real current data, the answer is always NO, with exact,
itemized reasons, never an invented threshold.

This directly implements Phase 31 Part 9 items 1-7 (dataset extraction via
build_learning_dataset, dataset/leakage/duplicate/customer/outcome
integrity via the existing validators) as CHECKS only — items 8-13
(training, evaluation, model version creation, registry storage,
activation, rollback) are deliberately NOT implemented here or anywhere
else in this phase, because current data does not satisfy the
prerequisites this gate itself checks for.
"""
from __future__ import annotations

from typing import Any

NOT_READY = "TRAINING_NOT_READY"
# Reachable only once every real prerequisite this gate checks is
# genuinely satisfied AND an approved minimum-dataset threshold exists.
# This module never returns it today — see assess_training_eligibility().
ELIGIBLE = "TRAINING_ELIGIBLE"


def assess_training_eligibility() -> dict[str, Any]:
    """Read-only. Never trains, never mutates any store. Returns
    {status, reasons, checks} — status is NOT_READY unless every item in
    `checks` is satisfied AND an approved threshold exists (which it never
    does today, per training_readiness.py's own standing finding)."""
    from agent_core.learning.dataset import build_learning_dataset
    from agent_core.learning.observations import get_observation_store
    from agent_core.learning.training_readiness import (
        POINT_IN_TIME_THRESHOLD_NOT_DEFINED,
        assess_point_in_time_training_readiness,
    )
    from agent_core.learning.validator import DATA_LEAKAGE_DETECTED, HEALTHY, validate_dataset, validate_observations

    reasons: list[str] = []
    checks: dict[str, Any] = {}

    # 1/2 — dataset extraction + validation
    dataset_quality = validate_dataset()
    checks["dataset_quality_status"] = dataset_quality["data_quality_status"]
    if dataset_quality["data_quality_status"] != HEALTHY:
        reasons.append(f"Evidence dataset quality is {dataset_quality['data_quality_status']!r}, not HEALTHY.")

    # 3 — leakage validation (also covers 9 — mutable/tamper detection)
    observation_validation = validate_observations()
    checks["observation_validation_status"] = observation_validation["status"]
    if observation_validation["status"] == DATA_LEAKAGE_DETECTED:
        reasons.append("Temporal leakage was detected in the observation store.")
    elif observation_validation["status"] != HEALTHY:
        reasons.append(f"Observation store status is {observation_validation['status']!r}, not HEALTHY.")

    # 4 — duplicate validation: evidence_id and observation_id are both
    # already content-hashed (evidence_store.make_evidence_id,
    # observations.compute_observation_id), so structural duplication is
    # prevented by construction; validate_observations() additionally
    # checks for a hand-edited duplicate (DUPLICATE_OBSERVATION_IDENTITY).
    duplicate_errors = [e for e in observation_validation.get("errors", []) if e.get("code") == "DUPLICATE_OBSERVATION_IDENTITY"]
    checks["duplicate_observations_found"] = len(duplicate_errors)
    if duplicate_errors:
        reasons.append(f"{len(duplicate_errors)} duplicate observation identity error(s) detected.")

    # 5 — customer integrity: every CUSTOMER_SCOPED example must carry a
    # real canonical_customer_id (already enforced at write time by
    # evidence_store.set_canonical_customer_id() and re-checked by
    # validate_dataset()/validate_observations() INVALID_CUSTOMER_LINKAGE).
    customer_linkage_errors = [e for e in observation_validation.get("errors", []) if e.get("code") == "INVALID_CUSTOMER_LINKAGE"]
    checks["invalid_customer_linkage_found"] = len(customer_linkage_errors)
    if customer_linkage_errors:
        reasons.append(f"{len(customer_linkage_errors)} invalid customer-linkage error(s) detected.")

    # 6 — outcome integrity + 7 — train/val/test separation feasibility:
    # point-in-time readiness already aggregates real evaluable, time-
    # order-valid example counts; a real split cannot be assessed as
    # feasible without knowing that count first.
    pit_readiness = assess_point_in_time_training_readiness()
    checks["point_in_time_readiness_status"] = pit_readiness["status"]
    evaluable_count = pit_readiness.get("evaluable_point_in_time_examples", 0)
    checks["evaluable_point_in_time_examples"] = evaluable_count
    if pit_readiness["status"] != POINT_IN_TIME_THRESHOLD_NOT_DEFINED:
        reasons.append(f"Point-in-time readiness is {pit_readiness['status']!r}: {pit_readiness.get('reason', '')}")

    # Even in the best real case reachable today (status ==
    # THRESHOLD_NOT_DEFINED), no approved minimum dataset size exists
    # anywhere in this project — the standing, never-invented threshold.
    reasons.append(
        "No MD-approved or technically-approved minimum training dataset size exists for any category — "
        "see agent_core.learning.training_readiness.PROPOSED_TECHNICAL_PREREQUISITES for a documented, "
        "not-yet-approved starting point."
    )

    dataset = build_learning_dataset()
    checks["total_examples"] = dataset["total_examples"]
    checks["evaluable_examples"] = dataset["evaluable_examples"]

    return {
        "status": NOT_READY,
        "reasons": reasons,
        "checks": checks,
    }

"""Training Readiness Detector — Phase 23, Part G.

Never trains anything. Only counts REAL accumulated evidence per category
and reports an honest status. READY_FOR_EVALUATION means at least one
record in that category has progressed past "no outcome data" (i.e. the
Evaluation Engine has something non-trivial to look at) — this is an
objective fact about the data, not an invented number. READY_FOR_TRAINING
is never returned: no MD-approved or technically-approved minimum dataset
size exists anywhere in this project (PHASE13_MD_DECISION_QUESTIONS.md's
10 questions do not cover this, and none has been answered regardless) —
inventing one here would be exactly the kind of fabricated threshold this
phase's instructions prohibit.
"""
from __future__ import annotations

from typing import Any

from agent_core.learning.accumulation import assess_accumulation_status
from agent_core.learning.evidence_store import RECOMMENDATION_CATEGORIES, get_evidence_store
from agent_core.learning.outcome_tracker import NOT_YET_EVALUABLE, check_outcome
from agent_core.learning.validator import validate_dataset

# Phase 25, Part 6 — real, evidence-based blocker names only. Every one of
# these is either an objective fact about the current data (zero evaluable
# records; every evaluable record shares one outcome, which is useless for
# distinguishing correct from incorrect; zero automatic outcome source
# exists for any category — see outcome_tracker.py) or the standing,
# never-answered threshold question. None is an invented number.
THRESHOLD_NOT_DEFINED_BLOCKER = "threshold_not_defined"
INSUFFICIENT_EVALUABLE_RECORDS = "insufficient_evaluable_records"
INSUFFICIENT_OUTCOME_DIVERSITY = "insufficient_outcome_diversity"
NO_AUTOMATIC_OUTCOME_SOURCE = "no_automatic_outcome_source"

NOT_READY = "NOT_READY"
COLLECTING_DATA = "COLLECTING_DATA"
READY_FOR_EVALUATION = "READY_FOR_EVALUATION"
THRESHOLD_NOT_DEFINED = "THRESHOLD_NOT_DEFINED"

# Phase 30, Part 10 — the granular point-in-time readiness vocabulary.
# Distinct from (and does not replace) assess_training_readiness() above,
# whose existing contract and tests are unchanged. READY_FOR_TRAINING is
# defined here for a FUTURE state once an approved threshold exists; this
# module's own assess_point_in_time_training_readiness() never returns it,
# for exactly the same reason THRESHOLD_NOT_DEFINED_BLOCKER is never
# removed above — no MD-approved or technically-approved minimum dataset
# size exists anywhere in this project.
POINT_IN_TIME_NO_DATA = "NO_DATA"
POINT_IN_TIME_DATA_COLLECTING = "DATA_COLLECTING"
POINT_IN_TIME_INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
POINT_IN_TIME_DATA_QUALITY_FAILED = "DATA_QUALITY_FAILED"
POINT_IN_TIME_TEMPORAL_LEAKAGE = "TEMPORAL_LEAKAGE"
POINT_IN_TIME_READY_FOR_TRAINING = "READY_FOR_TRAINING"
POINT_IN_TIME_THRESHOLD_NOT_DEFINED = "THRESHOLD_NOT_DEFINED"

# Phase 28, Part 9 — PROPOSED technical prerequisites for a FUTURE training
# decision. These are NOT active rules: nothing in assess_training_readiness()
# reads this dict, and "training_readiness" below still always returns
# THRESHOLD_NOT_DEFINED regardless of what these numbers say. This exists
# only so a future MD/technical review has a concrete, named starting point
# to approve, amend, or reject — never to let this system quietly start
# calling itself "ready" once these happen to be met. Values are technical
# judgment (small-sample-statistics conventions), not a business decision,
# and are explicitly labelled PROPOSED for that reason.
PROPOSED_TECHNICAL_PREREQUISITES = {
    "status": "PROPOSED — not an active rule, not MD-approved",
    "minimum_valid_examples_per_category": 30,
    "minimum_outcome_diversity": "at least 2 distinct outcome_status values represented",
    "minimum_category_coverage": "at least 2 of the 5 RECOMMENDATION_CATEGORIES with evaluable examples",
    "maximum_duplicate_rate": "0% (evidence_id is already a content hash, so an approved dataset must show 0 duplicate keys)",
    "label_consistency": "no evidence_id may carry two contradictory outcome_status values in its outcome_history without the later one being a genuine correction, timestamped after the former",
    "temporal_separation": "train/validation/test splits must be split by time (earliest examples train, latest test), never randomly shuffled, to avoid future information leaking into a historical split",
    "leakage_checks": "no feature derived from outcome_status/outcome_checked_at/evaluation_status may be used as a model INPUT — those fields are the label, never a feature",
    "evaluation_baseline": "a trivial baseline (e.g. majority-class / current deterministic rule) must be scored on the same held-out split before any trained model is considered an improvement",
    "rollback_capability": "a previous model version (or the current deterministic rule, if no model has ever been promoted) must remain immediately restorable before any new model is promoted",
}


def _assess(records: list) -> dict[str, Any]:
    count = len(records)
    if count == 0:
        return {"status": NOT_READY, "evidence_count": 0}
    evaluable = sum(1 for r in records if check_outcome(r)["status"] not in NOT_YET_EVALUABLE)
    if evaluable > 0:
        return {"status": READY_FOR_EVALUATION, "evidence_count": count, "evaluable_count": evaluable}
    return {"status": COLLECTING_DATA, "evidence_count": count, "evaluable_count": 0}


def _outcome_source_breakdown(records: list) -> dict[str, int]:
    """Real counts only. Phase 34 — 'automatic' can now be genuinely
    non-zero (see agent_core.learning.automatic_observation), but only for
    the narrow sales/CUSTOMER_SCOPED case that module documents; every
    other category still reports 0 automatic outcomes, honestly."""
    human = sum(1 for r in records if r.outcome_source == "human")
    automatic = sum(1 for r in records if r.outcome_source == "automatic")
    return {"human": human, "automatic": automatic}


# Phase 34, Part 13 — explicit statuses so "many outcomes of one class"
# can never be silently read as readiness. NO_EVALUABLE_OUTCOMES: no
# record has a real outcome_status yet. SINGLE_CLASS: every evaluable
# record shares exactly one outcome_status (all SUCCESS, or all OBSERVED,
# etc.) — useless for distinguishing correct from incorrect, exactly the
# 100-SUCCESS/0-FAILURE/0-INCONCLUSIVE example Part 13 gives. DIVERSE: 2+
# distinct outcome_status values are represented.
NO_EVALUABLE_OUTCOMES = "NO_EVALUABLE_OUTCOMES"
SINGLE_CLASS = "SINGLE_CLASS"
DIVERSE = "DIVERSE"


def _outcome_diversity(records: list) -> dict[str, Any]:
    evaluable_with_outcome = [r for r in records if r.outcome_status and check_outcome(r)["status"] not in NOT_YET_EVALUABLE]
    distinct = sorted({r.outcome_status for r in evaluable_with_outcome})
    if not evaluable_with_outcome:
        status = NO_EVALUABLE_OUTCOMES
    elif len(distinct) <= 1:
        status = SINGLE_CLASS
    else:
        status = DIVERSE
    return {"distinct_outcome_count": len(distinct), "outcomes_represented": distinct, "evaluable_with_outcome_count": len(evaluable_with_outcome), "status": status}


def _customer_scope_breakdown(records: list) -> dict[str, int]:
    """Phase 34, Part 12 items 11/12 — customer-scoped vs business-scoped
    example counts. UNRESOLVED (a customer name present but identity
    resolution is still pending MATCH_REVIEW_REQUIRED/CONFLICT review) is
    reported separately from both — Part 18 requires it never be counted
    as a verified customer-scoped example."""
    return {
        "customer_scoped": sum(1 for r in records if r.customer_scope_status == "CUSTOMER_SCOPED"),
        "generic_business_scoped": sum(1 for r in records if r.customer_scope_status in (None, "GENERIC")),
        "unresolved_pending_review": sum(1 for r in records if r.customer_scope_status == "UNRESOLVED"),
    }


def _blockers(overall: dict[str, Any], outcome_sources: dict[str, int], recommendations: list) -> list[str]:
    blockers = [THRESHOLD_NOT_DEFINED_BLOCKER]
    evaluable = overall.get("evaluable_count", 0)
    if evaluable == 0:
        blockers.append(INSUFFICIENT_EVALUABLE_RECORDS)
    else:
        distinct_outcomes = {r.outcome_status for r in recommendations if r.outcome_status and check_outcome(r)["status"] not in NOT_YET_EVALUABLE}
        if len(distinct_outcomes) <= 1:
            blockers.append(INSUFFICIENT_OUTCOME_DIVERSITY)
    if outcome_sources["automatic"] == 0:
        blockers.append(NO_AUTOMATIC_OUTCOME_SOURCE)
    return blockers


def assess_training_readiness() -> dict[str, Any]:
    store = get_evidence_store()
    all_records = store.list_all()

    recommendations = [r for r in all_records if r.evidence_type == "recommendation"]
    predictions = [r for r in all_records if r.evidence_type == "prediction"]
    alerts = [r for r in all_records if r.evidence_type == "alert"]
    snapshots = [r for r in all_records if r.evidence_type == "snapshot"]

    recommendation_by_category = {
        category: _assess([r for r in recommendations if r.category == category])
        for category in RECOMMENDATION_CATEGORIES
    }
    overall = _assess(recommendations)
    outcome_sources = _outcome_source_breakdown(recommendations)
    data_quality = validate_dataset()
    accumulation = assess_accumulation_status()

    return {
        "recommendations": {"overall": overall, "by_category": recommendation_by_category},
        "predictions": _assess(predictions),
        "alerts": _assess(alerts),
        "snapshots": _assess(snapshots),
        # Phase 25, Part 6 additions — all derived from the same real data
        # already assembled above; nothing new is computed elsewhere.
        "data_collection_status": overall["status"],
        "data_quality_status": data_quality["data_quality_status"],
        "data_quality_summary": {
            "total_records": data_quality["total_records"],
            "valid_records": data_quality["valid_records"],
            "invalid_records": data_quality["invalid_records"],
            "warning_count": len(data_quality["warnings"]),
        },
        "evaluable_record_count": overall.get("evaluable_count", 0),
        "outcome_source_breakdown": outcome_sources,
        # Phase 34, Part 12 — outcome diversity and customer/business scope
        # breakdown, both computed fresh from the same real evidence
        # already assembled above; nothing new is stored.
        "outcome_diversity": _outcome_diversity(recommendations),
        "customer_scope_breakdown": _customer_scope_breakdown(recommendations),
        "blockers": _blockers(overall, outcome_sources, recommendations),
        # Phase 26, Part 6 — "active" means "has produced at least one real
        # record to date," never a recency claim (a time-window definition
        # like "active if seen in the last N days" would itself be an
        # invented threshold, exactly what this module must not do).
        "collection_status": {
            "evidence_collection_active": accumulation["total_evidence_records"] > 0,
            "feedback_collection_active": accumulation["total_feedback_records"] > 0,
            "outcome_collection_active": accumulation["total_outcomes"] > 0,
        },
        "training_readiness": THRESHOLD_NOT_DEFINED,
        "training_readiness_reason": (
            "No MD-approved or technically-approved minimum dataset size exists for any category "
            "(see PHASE13_MD_DECISION_QUESTIONS.md) — reporting a READY_FOR_TRAINING status without "
            "one would be an invented threshold, which this system does not do."
        ),
        # Phase 28 — surfaced for visibility only; see the module-level
        # docstring on PROPOSED_TECHNICAL_PREREQUISITES. Does not affect
        # training_readiness or blockers above in any way.
        "proposed_technical_prerequisites": PROPOSED_TECHNICAL_PREREQUISITES,
    }


def assess_point_in_time_training_readiness() -> dict[str, Any]:
    """Phase 30 — the point-in-time-aware companion to
    assess_training_readiness() above. Distinguishes objective data states
    (NO_DATA / DATA_COLLECTING / INSUFFICIENT_DATA / DATA_QUALITY_FAILED /
    TEMPORAL_LEAKAGE / THRESHOLD_NOT_DEFINED) without ever inventing a
    numeric threshold — READY_FOR_TRAINING remains unreachable today for
    the same reason assess_training_readiness() never returns it."""
    from agent_core.learning.dataset import TIME_ORDER_VALID, build_learning_dataset
    from agent_core.learning.observations import get_observation_store
    from agent_core.learning.outcome_tracker import NOT_YET_EVALUABLE
    from agent_core.learning.validator import DATA_LEAKAGE_DETECTED, INVALID, validate_observations

    obs_store = get_observation_store()
    total_observations = obs_store.count()

    if total_observations == 0:
        return {
            "status": POINT_IN_TIME_NO_DATA,
            "reason": "No point-in-time observations have been captured yet.",
            "total_observations": 0,
        }

    validation = validate_observations()
    if validation["status"] == DATA_LEAKAGE_DETECTED:
        return {
            "status": POINT_IN_TIME_TEMPORAL_LEAKAGE,
            "reason": "Leakage-class errors were detected in the observation store — see errors for the exact machine-readable codes.",
            "total_observations": total_observations,
            "errors": validation["errors"],
        }
    if validation["status"] == INVALID:
        return {
            "status": POINT_IN_TIME_DATA_QUALITY_FAILED,
            "reason": "Structural validation errors were detected in the observation store (not leakage-class) — see errors.",
            "total_observations": total_observations,
            "errors": validation["errors"],
        }

    dataset = build_learning_dataset()
    time_valid_examples = [e for e in dataset["examples"] if e.get("point_in_time_status") == TIME_ORDER_VALID]
    customer_scoped_examples = [e for e in time_valid_examples if e.get("customer_scope_status") == "CUSTOMER_SCOPED"]
    evaluable_point_in_time_examples = [
        e for e in time_valid_examples if e.get("evaluation_status") not in NOT_YET_EVALUABLE and e.get("evaluation_status") is not None
    ]

    if not customer_scoped_examples and not time_valid_examples:
        return {
            "status": POINT_IN_TIME_INSUFFICIENT_DATA,
            "reason": "Observations exist but none are time-order-valid — every example predates Phase 30's observation capture or failed the timestamp check.",
            "total_observations": total_observations,
        }

    if not evaluable_point_in_time_examples:
        return {
            "status": POINT_IN_TIME_DATA_COLLECTING,
            "reason": "Time-order-valid observations exist, but none yet have a real, evaluable outcome attached.",
            "total_observations": total_observations,
            "time_order_valid_examples": len(time_valid_examples),
        }

    return {
        "status": POINT_IN_TIME_THRESHOLD_NOT_DEFINED,
        "reason": (
            "At least one time-order-valid, evaluable point-in-time example exists. The only reason this is not "
            "READY_FOR_TRAINING is that no MD-approved or technically-approved minimum dataset size exists — "
            "inventing one here would be exactly the fabricated threshold this system does not do."
        ),
        "total_observations": total_observations,
        "time_order_valid_examples": len(time_valid_examples),
        "evaluable_point_in_time_examples": len(evaluable_point_in_time_examples),
    }

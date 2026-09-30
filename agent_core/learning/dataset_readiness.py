"""Learning Dataset Readiness — Phase 35.

Builds a rigorous, structured readiness report ON TOP OF the existing,
unmodified learning infrastructure — agent_core.learning.dataset,
validator, outcome_tracker, evaluation, accumulation, automatic_observation.
Nothing here recomputes evidence/feedback/outcome/evaluation logic; every
function iterates the SAME real, persisted evidence store (or the SAME
already-built build_learning_dataset() examples) those modules already
produce.

No ML training threshold is invented anywhere in this module — every
"insufficient"/"blocker" determination is either a structural fact (you
cannot chronologically split 1 example into two non-empty groups) or the
standing, never-approved THRESHOLD_NOT_DEFINED fact
agent_core.learning.training_readiness already established. Where this
phase's own spec asks for blocker/diversity vocabulary that differs from
Phase 25/26/34's existing (lowercase, differently-named) blockers/
diversity labels, this module computes an INDEPENDENT, additive report
using Phase 35's own requested vocabulary — it does not rename or replace
the existing, already-tested assess_training_readiness() output.

Vocabulary reconciliation note (Part 8): Phase 35's spec lists four
diversity labels — NO_OUTCOMES / ONE_CLASS_ONLY / DIVERSE_OUTCOMES /
INSUFFICIENT_DIVERSITY — where the first three are a clean 0/1/2+
distinct-class partition and the fourth has no independent, non-invented
definition of its own. This module treats INSUFFICIENT_DIVERSITY as the
blocker-list name for the "not diverse enough to train against" case
(covering both NO_OUTCOMES and ONE_CLASS_ONLY) while
`outcome_diversity_status` itself only ever reports one of the first
three, concrete, objective states — never a 4th, separately-defined state
requiring an invented balance threshold.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from agent_core.learning.dataset import TIME_ORDER_VALID, build_learning_dataset
from agent_core.learning.evidence_store import (
    CURRENT_SCHEMA_VERSION,
    FAILURE,
    INCONCLUSIVE,
    OBSERVED,
    SUCCESS,
)
from agent_core.learning.validator import INVALID, validate_dataset

# -- diversity -----------------------------------------------------------
NO_OUTCOMES = "NO_OUTCOMES"
ONE_CLASS_ONLY = "ONE_CLASS_ONLY"
DIVERSE_OUTCOMES = "DIVERSE_OUTCOMES"

# -- leakage risk ----------------------------------------------------------
NO_LEAKAGE_DETECTED = "NO_LEAKAGE_DETECTED"
LEAKAGE_DETECTED = "LEAKAGE_DETECTED"
POINT_IN_TIME_UNAVAILABLE = "POINT_IN_TIME_UNAVAILABLE"

# -- temporal split --------------------------------------------------------
TEMPORAL_SPLIT_READY = "TEMPORAL_SPLIT_READY"
TEMPORAL_SPLIT_INSUFFICIENT_DATA = "TEMPORAL_SPLIT_INSUFFICIENT_DATA"
# Structural minimum, not a business threshold: you cannot chronologically
# split fewer than 2 examples into two non-empty (train, validation) groups.
MIN_EXAMPLES_FOR_TEMPORAL_SPLIT = 2

# -- threshold ---------------------------------------------------------
THRESHOLD_NOT_DEFINED = "THRESHOLD_NOT_DEFINED"

# -- blockers (Phase 35's own requested vocabulary; parallel to, and never
# replacing, training_readiness.py's existing lowercase blocker names) --
BLOCKER_NO_OUTCOMES = "NO_OUTCOMES"
BLOCKER_THRESHOLD_NOT_DEFINED = "THRESHOLD_NOT_DEFINED"
BLOCKER_INSUFFICIENT_OUTCOME_DIVERSITY = "INSUFFICIENT_OUTCOME_DIVERSITY"
BLOCKER_INSUFFICIENT_TEMPORAL_COVERAGE = "INSUFFICIENT_TEMPORAL_COVERAGE"
BLOCKER_POINT_IN_TIME_UNAVAILABLE = "POINT_IN_TIME_UNAVAILABLE"
BLOCKER_DATA_QUALITY_FAILURE = "DATA_QUALITY_FAILURE"
BLOCKER_CATEGORY_SEPARATION_REQUIRED = "CATEGORY_SEPARATION_REQUIRED"
BLOCKER_INSUFFICIENT_CUSTOMER_COVERAGE = "INSUFFICIENT_CUSTOMER_COVERAGE"
BLOCKER_INSUFFICIENT_EVALUABLE_EXAMPLES = "INSUFFICIENT_EVALUABLE_EXAMPLES"

_SUPERVISED_LABEL_STATUSES = {"CORRECT", "INCORRECT", "INCONCLUSIVE"}
_NOT_EVALUABLE_EVAL_STATUSES = {"INSUFFICIENT_DATA", "PENDING", "DATA_NOT_AVAILABLE", None}


def _parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts)
    except ValueError:
        return None


def _is_evaluable(example: dict[str, Any]) -> bool:
    return example.get("evaluation_status") not in _NOT_EVALUABLE_EVAL_STATUSES


def _is_supervised(example: dict[str, Any]) -> bool:
    """Item 6/Part 7 — OBSERVED (or any non-CORRECT/INCORRECT/INCONCLUSIVE
    evaluation) is real signal but NEVER a positive supervised label. Only
    a real human-verified evaluation counts here — never changed by this
    phase's own vocabulary needs."""
    return example.get("evaluation_status") in _SUPERVISED_LABEL_STATUSES


# ======================================================================
# Outcome quality / diversity — Part 7 / 8
# ======================================================================


def assess_outcome_quality(examples: list[dict[str, Any]]) -> dict[str, Any]:
    total_outcomes = sum(1 for e in examples if e.get("outcome_status"))
    evaluable = [e for e in examples if _is_evaluable(e)]
    observed_only = sum(1 for e in examples if e.get("outcome_status") == OBSERVED)
    human = sum(1 for e in examples if e.get("outcome_source") == "human")
    automatic = sum(1 for e in examples if e.get("outcome_source") == "automatic")
    success = sum(1 for e in examples if e.get("outcome_status") == SUCCESS)
    failure = sum(1 for e in examples if e.get("outcome_status") == FAILURE)
    inconclusive = sum(1 for e in examples if e.get("outcome_status") == INCONCLUSIVE)
    return {
        "total_outcomes": total_outcomes,
        "evaluable_outcomes": len(evaluable),
        "observed_only_outcomes": observed_only,
        "human_outcomes": human,
        "automatic_outcomes": automatic,
        "success_count": success,
        "failure_count": failure,
        "inconclusive_count": inconclusive,
    }


def assess_outcome_diversity(examples: list[dict[str, Any]]) -> dict[str, Any]:
    """Item 7/8 — diversity is computed over SUPERVISED labels only
    (CORRECT/INCORRECT/INCONCLUSIVE evaluations), never OBSERVED — an
    all-OBSERVED dataset is NO_OUTCOMES for training-diversity purposes,
    exactly per Part 7's instruction that OBSERVED is not a positive
    supervised label."""
    supervised = [e for e in examples if _is_supervised(e)]
    distinct = sorted({e["evaluation_status"] for e in supervised})
    if not supervised:
        status = NO_OUTCOMES
    elif len(distinct) <= 1:
        status = ONE_CLASS_ONLY
    else:
        status = DIVERSE_OUTCOMES
    return {"status": status, "distinct_label_count": len(distinct), "labels_represented": distinct, "supervised_example_count": len(supervised)}


# ======================================================================
# Category coverage — Part 9
# ======================================================================


def assess_category_coverage(examples: list[dict[str, Any]]) -> dict[str, Any]:
    by_category: dict[str, dict[str, Any]] = {}
    for example in examples:
        category = example.get("category") or "UNCATEGORIZED"
        bucket = by_category.setdefault(category, {
            "evidence_count": 0, "outcome_count": 0, "evaluable_count": 0,
            "success": 0, "failure": 0, "inconclusive": 0, "observed": 0,
            "customer_scoped_count": 0, "generic_scoped_count": 0,
        })
        bucket["evidence_count"] += 1
        if example.get("outcome_status"):
            bucket["outcome_count"] += 1
        if _is_evaluable(example):
            bucket["evaluable_count"] += 1
        status = example.get("outcome_status")
        if status == SUCCESS:
            bucket["success"] += 1
        elif status == FAILURE:
            bucket["failure"] += 1
        elif status == INCONCLUSIVE:
            bucket["inconclusive"] += 1
        elif status == OBSERVED:
            bucket["observed"] += 1
        if example.get("customer_scope_status") == "CUSTOMER_SCOPED":
            bucket["customer_scoped_count"] += 1
        elif example.get("customer_scope_status") in (None, "GENERIC"):
            bucket["generic_scoped_count"] += 1

    categories_with_evaluable = [c for c, b in by_category.items() if b["evaluable_count"] > 0]
    # Structural, not invented: pooling evaluable examples across 2+
    # fundamentally distinct recommendation categories (outstanding
    # collection vs stock reorder vs sales, etc.) into one shared model
    # input would mix incompatible tasks — flagged whenever it could
    # actually happen, never as an arbitrary business judgment.
    category_separation_required = len(categories_with_evaluable) >= 2

    return {
        "by_category": by_category,
        "categories_with_evaluable_examples": sorted(categories_with_evaluable),
        "category_separation_required": category_separation_required,
    }


# ======================================================================
# Customer coverage — Part 10
# ======================================================================


def assess_customer_coverage(examples: list[dict[str, Any]]) -> dict[str, Any]:
    scoped = [e for e in examples if e.get("customer_scope_status") == "CUSTOMER_SCOPED" and e.get("canonical_customer_id")]
    per_customer: Counter[str] = Counter(e["canonical_customer_id"] for e in scoped)
    unique_customers = len(per_customer)
    evaluable_scoped = [e for e in scoped if _is_evaluable(e)]
    unique_customers_with_evaluable_outcome = len({e["canonical_customer_id"] for e in evaluable_scoped})

    max_customer_share_pct = None
    if scoped:
        max_customer_share_pct = round(max(per_customer.values()) / len(scoped) * 100, 1)

    return {
        "unique_customers": unique_customers,
        "examples_per_customer": dict(per_customer),
        "unique_customers_with_evaluable_outcome": unique_customers_with_evaluable_outcome,
        # Descriptive only — never a pass/fail concentration threshold.
        "max_customer_share_pct": max_customer_share_pct,
    }


# ======================================================================
# Business coverage — Part 11
# ======================================================================


def assess_business_coverage(examples: list[dict[str, Any]]) -> dict[str, Any]:
    dates = sorted(d for d in (e.get("recommendation_timestamp") for e in examples) if d)
    return {
        "unique_customers": len({e["canonical_customer_id"] for e in examples if e.get("canonical_customer_id")}),
        "recommendation_categories": sorted({e["category"] for e in examples if e.get("category")}),
        "source_types": sorted({e["source"] for e in examples if e.get("source")}),
        "date_range": {"earliest": dates[0] if dates else None, "latest": dates[-1] if dates else None},
    }


# ======================================================================
# Temporal coverage / split readiness — Part 6
# ======================================================================


def assess_temporal_coverage(examples: list[dict[str, Any]]) -> dict[str, Any]:
    all_dated = sorted((e["recommendation_timestamp"], e) for e in examples if e.get("recommendation_timestamp"))
    evaluable_dated = sorted((e["recommendation_timestamp"], e) for e in examples if e.get("recommendation_timestamp") and _is_evaluable(e))

    def _span(dated: list[tuple[str, dict]]) -> dict[str, Any]:
        if not dated:
            return {"earliest": None, "latest": None, "span_days": None}
        earliest, latest = dated[0][0], dated[-1][0]
        e_dt, l_dt = _parse(earliest), _parse(latest)
        span_days = (l_dt - e_dt).days if e_dt and l_dt else None
        return {"earliest": earliest, "latest": latest, "span_days": span_days}

    overall = _span(all_dated)
    evaluable_span = _span(evaluable_dated)

    if len(evaluable_dated) < MIN_EXAMPLES_FOR_TEMPORAL_SPLIT:
        split_status = TEMPORAL_SPLIT_INSUFFICIENT_DATA
        split_candidate = None
    else:
        midpoint_index = len(evaluable_dated) // 2
        split_status = TEMPORAL_SPLIT_READY
        split_candidate = {
            "train_candidate_count": midpoint_index,
            "validation_candidate_count": len(evaluable_dated) - midpoint_index,
            "split_boundary_timestamp": evaluable_dated[midpoint_index][0],
        }

    return {
        "overall": overall,
        "evaluable": evaluable_span,
        "temporal_split_status": split_status,
        "split_candidate": split_candidate,
        "min_examples_for_split_structural_minimum": MIN_EXAMPLES_FOR_TEMPORAL_SPLIT,
    }


# ======================================================================
# Leakage risk — Part 5 (reuses Phase 30's validate_observations() and
# dataset.py's own per-example point_in_time_status; no new leakage logic)
# ======================================================================


def assess_leakage_risk(examples: list[dict[str, Any]]) -> dict[str, Any]:
    from agent_core.learning.observations import get_observation_store
    from agent_core.learning.validator import DATA_LEAKAGE_DETECTED, validate_observations

    total_observations = get_observation_store().count()
    if total_observations == 0:
        return {
            "leakage_risk": POINT_IN_TIME_UNAVAILABLE,
            "reason": "No point-in-time observations have been captured yet — point-in-time reconstruction is not currently possible.",
            "time_order_valid_examples": 0,
            "not_training_ready_examples": sum(1 for e in examples if e.get("point_in_time_status") != TIME_ORDER_VALID),
        }

    observation_validation = validate_observations()
    time_order_valid = sum(1 for e in examples if e.get("point_in_time_status") == TIME_ORDER_VALID)
    not_training_ready = sum(1 for e in examples if e.get("point_in_time_status") != TIME_ORDER_VALID)

    if observation_validation["status"] == DATA_LEAKAGE_DETECTED or not_training_ready > 0:
        risk = LEAKAGE_DETECTED
    else:
        risk = NO_LEAKAGE_DETECTED

    return {
        "leakage_risk": risk,
        "observation_validation_status": observation_validation["status"],
        "observation_validation_errors": observation_validation["errors"],
        "time_order_valid_examples": time_order_valid,
        "not_training_ready_examples": not_training_ready,
    }


# ======================================================================
# Dataset fingerprint — Part 14
# ======================================================================


def compute_dataset_fingerprint(dataset: dict[str, Any]) -> dict[str, Any]:
    """Deterministic — two calls against UNCHANGED underlying data produce
    the identical hash. Excludes only the dataset's own `generated_at`
    (the timestamp of THIS call, not part of the data)."""
    hashable_examples = sorted(
        (json.dumps({k: v for k, v in e.items()}, sort_keys=True, default=str) for e in dataset["examples"])
    )
    raw = json.dumps({"examples": hashable_examples, "schema_version": dataset["schema_version"]}, sort_keys=True)
    dataset_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    record_count = dataset["total_examples"]
    return {
        "dataset_version": f"v{dataset['schema_version']}-{record_count}rec-{dataset_hash[:12]}",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "record_count": record_count,
        "schema_version": dataset["schema_version"],
        "data_quality_status": dataset["data_quality_status"],
        "dataset_hash": dataset_hash,
    }


# ======================================================================
# Duplicate detection (Part 3 `duplicate_count`) — reuses validator.py's
# already-computed errors/warnings rather than re-deriving duplicate logic.
# ======================================================================


def _duplicate_count() -> int:
    result = validate_dataset("recommendation")
    return sum(1 for msg in (result["errors"] + result["warnings"]) if "duplicate" in msg.lower())


# ======================================================================
# Blockers (Phase 35's own vocabulary) — Part 12
# ======================================================================


def _assemble_blockers(
    *, evaluable_count: int, outcome_labeled_count: int, diversity_status: str,
    temporal_status: str, leakage_risk: str, data_quality_status: str,
    category_separation_required: bool, unique_customers_with_evaluable_outcome: int,
    unique_customers: int,
) -> list[str]:
    blockers = [BLOCKER_THRESHOLD_NOT_DEFINED]
    if outcome_labeled_count == 0:
        blockers.append(BLOCKER_NO_OUTCOMES)
    if evaluable_count == 0:
        blockers.append(BLOCKER_INSUFFICIENT_EVALUABLE_EXAMPLES)
    if diversity_status in (NO_OUTCOMES, ONE_CLASS_ONLY):
        blockers.append(BLOCKER_INSUFFICIENT_OUTCOME_DIVERSITY)
    if temporal_status == TEMPORAL_SPLIT_INSUFFICIENT_DATA:
        blockers.append(BLOCKER_INSUFFICIENT_TEMPORAL_COVERAGE)
    if leakage_risk == POINT_IN_TIME_UNAVAILABLE:
        blockers.append(BLOCKER_POINT_IN_TIME_UNAVAILABLE)
    if leakage_risk == LEAKAGE_DETECTED or data_quality_status == INVALID:
        blockers.append(BLOCKER_DATA_QUALITY_FAILURE)
    if category_separation_required:
        blockers.append(BLOCKER_CATEGORY_SEPARATION_REQUIRED)
    if evaluable_count > 0 and unique_customers > 0 and unique_customers_with_evaluable_outcome == 0:
        blockers.append(BLOCKER_INSUFFICIENT_CUSTOMER_COVERAGE)
    return blockers


# ======================================================================
# Top-level report — Part 3
# ======================================================================


def build_dataset_readiness_report(evidence_type: str = "recommendation") -> dict[str, Any]:
    dataset = build_learning_dataset(evidence_type)
    examples = dataset["examples"]

    outcome_quality = assess_outcome_quality(examples)
    diversity = assess_outcome_diversity(examples)
    category_coverage = assess_category_coverage(examples)
    customer_coverage = assess_customer_coverage(examples)
    business_coverage = assess_business_coverage(examples)
    temporal_coverage = assess_temporal_coverage(examples)
    leakage = assess_leakage_risk(examples)
    fingerprint = compute_dataset_fingerprint(dataset)
    data_quality = validate_dataset(evidence_type)

    business_scoped = sum(1 for e in examples if e.get("customer_scope_status") in (None, "GENERIC"))
    customer_scoped = sum(1 for e in examples if e.get("customer_scope_status") == "CUSTOMER_SCOPED")

    blockers = _assemble_blockers(
        evaluable_count=outcome_quality["evaluable_outcomes"],
        outcome_labeled_count=outcome_quality["total_outcomes"],
        diversity_status=diversity["status"],
        temporal_status=temporal_coverage["temporal_split_status"],
        leakage_risk=leakage["leakage_risk"],
        data_quality_status=data_quality["data_quality_status"],
        category_separation_required=category_coverage["category_separation_required"],
        unique_customers_with_evaluable_outcome=customer_coverage["unique_customers_with_evaluable_outcome"],
        unique_customers=customer_coverage["unique_customers"],
    )

    return {
        "total_examples": dataset["total_examples"],
        "outcome_labeled_examples": outcome_quality["total_outcomes"],
        "evaluable_examples": outcome_quality["evaluable_outcomes"],
        "success_count": outcome_quality["success_count"],
        "failure_count": outcome_quality["failure_count"],
        "inconclusive_count": outcome_quality["inconclusive_count"],
        "observed_only_count": outcome_quality["observed_only_outcomes"],
        "customer_scoped_examples": customer_scoped,
        "business_scoped_examples": business_scoped,
        "data_quality_status": data_quality["data_quality_status"],
        "duplicate_count": _duplicate_count(),
        "leakage_risk": leakage["leakage_risk"],
        "temporal_coverage": temporal_coverage,
        "category_coverage": category_coverage,
        "customer_coverage": customer_coverage,
        "business_coverage": business_coverage,
        "outcome_diversity": diversity,
        "dataset_fingerprint": fingerprint,
        "threshold_status": THRESHOLD_NOT_DEFINED,
        "blockers": blockers,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


# ======================================================================
# Training candidate export — Part 13
# ======================================================================

EXPORT_TYPE_TRAINING_CANDIDATE = "TRAINING_CANDIDATE"


def _make_evaluation_id(evidence_id: str, evaluation_status: str | None, outcome_id: str | None) -> str:
    raw = f"{evidence_id}|{evaluation_status}|{outcome_id}"
    return "evaluation_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def build_training_candidate_export(evidence_type: str = "recommendation") -> dict[str, Any]:
    """Deterministic. Only ever includes TIME_ORDER_VALID examples (Part
    5 — never exports a leakage-risk example as a training candidate).
    `label` is populated ONLY for a real supervised evaluation
    (CORRECT/INCORRECT/INCONCLUSIVE) — an OBSERVED (or pending/insufficient)
    example is still exported for context but with label=None,
    label_available=False, per Part 7/13."""
    from agent_core.learning.observations import get_observation_store

    dataset = build_learning_dataset(evidence_type)
    fingerprint = compute_dataset_fingerprint(dataset)
    obs_store = get_observation_store()

    candidates = []
    for example in dataset["examples"]:
        if example.get("point_in_time_status") != TIME_ORDER_VALID:
            continue
        evidence_id = example["evidence_id"]
        observations = obs_store.list_by_evidence_id(evidence_id)
        feature_metadata = observations[0].feature_payload if observations else None

        supervised = _is_supervised(example)
        evaluation_id = _make_evaluation_id(evidence_id, example.get("evaluation_status"), example.get("outcome_id"))

        candidates.append({
            "example_id": evidence_id,  # one evidence record == one training candidate today (latest outcome only)
            "evidence_id": evidence_id,
            "outcome_id": example.get("outcome_id"),
            "evaluation_id": evaluation_id,
            "feature_time": example.get("feature_timestamp"),
            "outcome_time": example.get("outcome_timestamp"),
            "customer_scope": example.get("customer_scope_status"),
            "canonical_customer_id": example.get("canonical_customer_id"),
            "category": example.get("category"),
            "feature_metadata": feature_metadata,
            "label": example.get("outcome_status") if supervised else None,
            "label_available": supervised,
            "provenance": {
                "source": example.get("source"),
                "data_quality": example.get("data_quality"),
                "outcome_source": example.get("outcome_source"),
                "point_in_time_status": example.get("point_in_time_status"),
            },
            "schema_version": example.get("schema_version", CURRENT_SCHEMA_VERSION),
        })

    return {
        "export_type": EXPORT_TYPE_TRAINING_CANDIDATE,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_version": fingerprint["dataset_version"],
        "dataset_hash": fingerprint["dataset_hash"],
        "candidate_count": len(candidates),
        "candidates": candidates,
    }

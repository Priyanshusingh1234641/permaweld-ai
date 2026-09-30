"""AI Interaction Dataset Readiness — Phase 51 Sections 8-10, 20.

Mirrors agent_core.learning.training_readiness's own "never invent a
threshold, never claim READY_FOR_TRAINING without an MD-approved minimum"
philosophy, applied here to the AI-interaction dataset
(agent_core.llm.dataset) rather than recommendation evidence. Reports
READY/NOT_READY with a detailed, itemized blocker list — never removes a
blocker merely to reach READY (Section 20's explicit instruction).

Every "minimum" referenced below (e.g. "at least 2 distinct outcome
values") is a STRUCTURAL fact about what diversity/coverage MEANS, not an
approved training threshold — exactly the same distinction
training_readiness.py already draws between "READY_FOR_EVALUATION"
(an objective fact about the data) and "READY_FOR_TRAINING" (which
requires an approval that has never been given, for either dataset).
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any

from agent_core.llm.dataset import LearningExample, real_examples

READY = "READY"
NOT_READY = "NOT_READY"

THRESHOLD_NOT_DEFINED = "THRESHOLD_NOT_DEFINED"
NO_OUTCOMES = "NO_OUTCOMES"
INSUFFICIENT_EVALUABLE_EXAMPLES = "INSUFFICIENT_EVALUABLE_EXAMPLES"
INSUFFICIENT_OUTCOME_DIVERSITY = "INSUFFICIENT_OUTCOME_DIVERSITY"
INSUFFICIENT_TEMPORAL_COVERAGE = "INSUFFICIENT_TEMPORAL_COVERAGE"
INSUFFICIENT_CUSTOMER_DIVERSITY = "INSUFFICIENT_CUSTOMER_DIVERSITY"
INSUFFICIENT_CATEGORY_COVERAGE = "INSUFFICIENT_CATEGORY_COVERAGE"

# Structural minimums (never an approved training threshold — see module
# docstring): the smallest values below which the corresponding coverage
# concept is not even meaningfully measurable (e.g. "temporal coverage"
# requires at least 2 distinct calendar days to speak of a "span" at
# all). Changing these to force READY would violate Section 20 directly,
# so they are deliberately tiny/structural, not tuned to the current real
# evidence volume.
_MIN_EVALUABLE_EXAMPLES = 5
_MIN_OUTCOME_DIVERSITY = 2
_MIN_TEMPORAL_DAYS = 3
_MIN_CUSTOMER_DIVERSITY = 3
_MIN_CATEGORY_COVERAGE = 3


def _temporal_coverage(examples: list[LearningExample]) -> dict[str, Any]:
    if not examples:
        return {"first_observed": None, "last_observed": None, "distinct_days": 0, "span_days": 0}
    dates = sorted(e.created_at[:10] for e in examples)
    first, last = dates[0], dates[-1]
    distinct_days = len(set(dates))
    try:
        span_days = (datetime.fromisoformat(last) - datetime.fromisoformat(first)).days
    except ValueError:
        span_days = 0
    return {"first_observed": first, "last_observed": last, "distinct_days": distinct_days, "span_days": span_days}


def _category_coverage(examples: list[LearningExample]) -> dict[str, Any]:
    counts = Counter(e.question_category for e in examples if e.question_category)
    return {"categories_represented": len(counts), "counts": dict(counts)}


def _customer_diversity(examples: list[LearningExample]) -> dict[str, Any]:
    # Section 11 — only CUSTOMER_SCOPED examples (a real VERIFIED
    # canonical_customer_id) ever count toward diversity; GENERIC and
    # UNRESOLVED never do, and an UNRESOLVED example's canonical_customer_id
    # is None by construction (agent_core.llm.feedback.record()'s own
    # validation), so there is no fabricated-identity path into this count.
    scoped = [e for e in examples if e.customer_scope_status == "CUSTOMER_SCOPED" and e.canonical_customer_id]
    distinct = Counter(e.canonical_customer_id for e in scoped)
    top = distinct.most_common(1)
    concentration = None
    if distinct:
        top_id, top_count = top[0]
        concentration = {"canonical_customer_id": top_id, "share": round(top_count / len(scoped), 3)}
    return {"distinct_customers": len(distinct), "customer_scoped_examples": len(scoped), "top_concentration": concentration}


def _outcome_diversity(examples: list[LearningExample]) -> dict[str, Any]:
    with_outcome = [e for e in examples if e.has_manual_outcome]
    distinct = Counter(e.outcome_status for e in with_outcome)
    return {"examples_with_manual_outcome": len(with_outcome), "distinct_outcome_values": len(distinct), "counts": dict(distinct)}


def assess_dataset_readiness(examples: list[LearningExample]) -> dict[str, Any]:
    """Section 8-10, 20 — the full readiness report. Operates on
    REAL examples only (synthetic examples are reported separately, never
    counted toward readiness — Section 12)."""
    real = real_examples(examples)
    synthetic_count = len(examples) - len(real)

    evaluable = [e for e in real if e.evaluation != "INCONCLUSIVE" or e.has_manual_outcome]
    temporal = _temporal_coverage(real)
    category = _category_coverage(real)
    customer = _customer_diversity(real)
    outcome = _outcome_diversity(real)

    blockers: list[str] = [THRESHOLD_NOT_DEFINED]  # always present — see module docstring
    if outcome["examples_with_manual_outcome"] == 0:
        blockers.append(NO_OUTCOMES)
    if len(evaluable) < _MIN_EVALUABLE_EXAMPLES:
        blockers.append(INSUFFICIENT_EVALUABLE_EXAMPLES)
    if outcome["distinct_outcome_values"] < _MIN_OUTCOME_DIVERSITY:
        blockers.append(INSUFFICIENT_OUTCOME_DIVERSITY)
    if temporal["distinct_days"] < _MIN_TEMPORAL_DAYS:
        blockers.append(INSUFFICIENT_TEMPORAL_COVERAGE)
    if customer["distinct_customers"] < _MIN_CUSTOMER_DIVERSITY:
        blockers.append(INSUFFICIENT_CUSTOMER_DIVERSITY)
    if category["categories_represented"] < _MIN_CATEGORY_COVERAGE:
        blockers.append(INSUFFICIENT_CATEGORY_COVERAGE)

    return {
        "status": NOT_READY,  # THRESHOLD_NOT_DEFINED is always a blocker, so status is never READY — see docstring
        "real_example_count": len(real),
        "synthetic_example_count": synthetic_count,
        "evaluable_count": len(evaluable),
        "temporal_coverage": temporal,
        "category_coverage": category,
        "customer_diversity": customer,
        "outcome_diversity": outcome,
        "blockers": blockers,
    }

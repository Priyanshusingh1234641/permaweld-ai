"""AI Interaction Evaluation — Phase 51 Section 6.

Deterministic CORRECT/INCORRECT/INCONCLUSIVE evaluation for one real
FeedbackRecord, mirroring agent_core.learning.evaluation's own
"never claims correctness without real evidence behind it" philosophy —
extended here (not duplicated) with two real evidence sources this
project already collects: the reviewer-classified issue_category (Phase
48's 14-value taxonomy) and, when it exists, a real human-recorded
OutcomeRecord (Phase 51's own outcomes.py).

Section 6's explicit instruction: "Do not infer correctness solely from
the user's sentiment." `accepted=True` alone (no issue_category, no
outcome) is a sentiment signal, not a factual verdict — this module
deliberately evaluates that case as INCONCLUSIVE, never CORRECT, exactly
because inferring CORRECT from sentiment alone is the one thing Section 6
forbids. A real outcome or a real category classification is required to
reach a CORRECT or INCORRECT verdict.
"""
from __future__ import annotations

from typing import Any

from agent_core.learning.evidence_store import FAILURE, INCONCLUSIVE as OUTCOME_INCONCLUSIVE, SUCCESS
from agent_core.llm.feedback import (
    CORRECT,
    CROSS_DOMAIN_IDENTITY_ERROR,
    FeedbackRecord,
    INCORRECT_FACT,
    MISSING_DATA,
    MULTI_TOOL_MISSED_DATA,
    MULTI_TOOL_SUCCESS,
    MULTI_TOOL_WRONG_TOOL,
    NEEDS_CLARIFICATION,
    OTHER,
    SYSTEM_ERROR,
    UNHELPFUL_REASONING,
    UNSUPPORTED_INFERENCE,
    WRONG_CUSTOMER,
    WRONG_TOOL,
)
from agent_core.llm.outcomes import OutcomeRecord

EVAL_CORRECT = "CORRECT"
EVAL_INCORRECT = "INCORRECT"
EVAL_INCONCLUSIVE = "INCONCLUSIVE"
VALID_EVALUATIONS = frozenset({EVAL_CORRECT, EVAL_INCORRECT, EVAL_INCONCLUSIVE})

# Fixed, documented classification tables — never computed per-instance,
# never inferred from free text.
_CATEGORY_TO_EVALUATION = {
    CORRECT: EVAL_CORRECT,
    MULTI_TOOL_SUCCESS: EVAL_CORRECT,
    INCORRECT_FACT: EVAL_INCORRECT,
    WRONG_CUSTOMER: EVAL_INCORRECT,
    CROSS_DOMAIN_IDENTITY_ERROR: EVAL_INCORRECT,
    UNSUPPORTED_INFERENCE: EVAL_INCORRECT,
    WRONG_TOOL: EVAL_INCORRECT,
    MULTI_TOOL_WRONG_TOOL: EVAL_INCORRECT,
    NEEDS_CLARIFICATION: EVAL_INCONCLUSIVE,
    MISSING_DATA: EVAL_INCONCLUSIVE,
    MULTI_TOOL_MISSED_DATA: EVAL_INCONCLUSIVE,
    UNHELPFUL_REASONING: EVAL_INCONCLUSIVE,
    SYSTEM_ERROR: EVAL_INCONCLUSIVE,
    OTHER: EVAL_INCONCLUSIVE,
}

_OUTCOME_TO_EVALUATION = {
    SUCCESS: EVAL_CORRECT,
    FAILURE: EVAL_INCORRECT,
    OUTCOME_INCONCLUSIVE: EVAL_INCONCLUSIVE,
}


def evaluate_interaction(record: FeedbackRecord, outcome: OutcomeRecord | None = None) -> dict[str, Any]:
    """Returns {"evaluation": CORRECT|INCORRECT|INCONCLUSIVE, "basis": ...,
    "reason": ...} — `basis` names exactly which real evidence produced
    the verdict, so a reader never has to guess whether a CORRECT came
    from a real business outcome or merely a reviewer's category label.

    Precedence: a real human-recorded business OUTCOME (Phase 51's
    OutcomeRecord — "what actually happened") is stronger evidence than a
    reviewer's issue_category classification of the answer itself, so it
    takes priority when both exist. Falls back to issue_category when no
    outcome exists. Falls back to INCONCLUSIVE — never CORRECT — when
    neither a real outcome nor a real category exists, per Section 6's
    explicit "not from sentiment alone" rule.
    """
    if outcome is not None:
        verdict = _OUTCOME_TO_EVALUATION.get(outcome.outcome_status, EVAL_INCONCLUSIVE)
        return {
            "evaluation": verdict,
            "basis": "manual_outcome",
            "reason": f"Real human-recorded outcome ({outcome.outcome_status}) by {outcome.recorded_by}: {outcome.note}",
        }

    if record.issue_category and record.issue_category in _CATEGORY_TO_EVALUATION:
        verdict = _CATEGORY_TO_EVALUATION[record.issue_category]
        return {
            "evaluation": verdict,
            "basis": "issue_category",
            "reason": f"Reviewer-classified category: {record.issue_category}",
        }

    # No real outcome, no recognized category (including the common real
    # case: accepted=True with issue_category=None, i.e. a user simply
    # didn't flag a problem) — Section 6: sentiment alone is not proof.
    return {
        "evaluation": EVAL_INCONCLUSIVE,
        "basis": "no_evidence",
        "reason": "No real business outcome and no reviewer category classification exist for this interaction — 'accepted' alone is a sentiment signal, not a factual verdict.",
    }

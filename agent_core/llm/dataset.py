"""AI Interaction Learning Dataset — Phase 51 Section 7.

A read-only VIEW joining agent_core.llm.feedback's real FeedbackRecords
with their real agent_core.llm.outcomes.OutcomeRecord (if any) and
agent_core.llm.evaluation's deterministic verdict — mirrors
agent_core.learning.dataset.py's own "no new storage, no recomputation
of any business figure" philosophy exactly.

Section 7's explicit minimum-metadata list, and nothing more: no raw
question text is copied into the dataset (an example keeps only
`request_id`/`feedback_id` — enough to look the original record up, never
a duplicate copy of it), no tool payload, no full customer record.

Section 12 — every example is tagged real/synthetic directly from the
source FeedbackRecord's own is_synthetic flag, never re-derived or
assumed.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from agent_core.llm.evaluation import evaluate_interaction
from agent_core.llm.feedback import FeedbackRecord
from agent_core.llm.outcomes import OutcomeRecord


@dataclass
class LearningExample:
    feedback_id: str
    request_id: str | None
    question_category: str | None
    tools_used: list[str]
    tool_call_count: int | None
    grounded_answer_status: str
    issue_category: str | None
    evaluation: str
    evaluation_basis: str
    has_manual_outcome: bool
    outcome_status: str | None
    canonical_customer_id: str | None
    customer_scope_status: str | None
    is_synthetic: bool
    created_at: str
    latency_ms: float | None
    input_tokens: int | None
    output_tokens: int | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_example(record: FeedbackRecord, outcome: OutcomeRecord | None) -> LearningExample:
    result = evaluate_interaction(record, outcome=outcome)
    return LearningExample(
        feedback_id=record.feedback_id,
        request_id=record.request_id,
        question_category=record.question_category,
        tools_used=list(record.tools_used or []),
        tool_call_count=record.tool_call_count,
        grounded_answer_status=record.grounded_answer_status,
        issue_category=record.issue_category,
        evaluation=result["evaluation"],
        evaluation_basis=result["basis"],
        has_manual_outcome=outcome is not None,
        outcome_status=outcome.outcome_status if outcome is not None else None,
        canonical_customer_id=record.canonical_customer_id,
        customer_scope_status=record.customer_scope_status,
        is_synthetic=record.is_synthetic,
        created_at=record.created_at,
        latency_ms=record.latency_ms,
        input_tokens=record.input_tokens,
        output_tokens=record.output_tokens,
    )


def build_learning_dataset(
    feedback_records: list[FeedbackRecord],
    outcomes_by_feedback_id: dict[str, OutcomeRecord],
) -> list[LearningExample]:
    """Pure function — no store access itself, so it is trivially testable
    with isolated fixtures and trivially reusable against either the real
    stores or a temp-store test double."""
    return [build_example(r, outcomes_by_feedback_id.get(r.feedback_id)) for r in feedback_records]


def real_examples(examples: list[LearningExample]) -> list[LearningExample]:
    """Section 12 — the one place "real evidence" is filtered from
    "everything", so every caller uses the identical definition."""
    return [e for e in examples if not e.is_synthetic]


def synthetic_examples(examples: list[LearningExample]) -> list[LearningExample]:
    return [e for e in examples if e.is_synthetic]

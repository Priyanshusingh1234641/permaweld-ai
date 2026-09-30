"""Customer learning history — Phase 29.

The read side of the Customer 360 <-> Learning Intelligence connection.
Stores nothing new: reads agent_core.learning.evidence_store's existing
records filtered by canonical_customer_id (Phase 29's own addition to that
schema). Never copies a customer's full financial history into a learning
record — the connection is the id alone; this function is how a caller
resolves that id back into a small, real summary on demand.
"""
from __future__ import annotations

from typing import Any


def build_customer_learning_history(canonical_customer_id: str) -> dict[str, Any]:
    from agent_core.learning.evaluation import evaluate
    from agent_core.learning.evidence_store import get_evidence_store

    store = get_evidence_store()
    records = store.list_by_canonical_customer_id(canonical_customer_id)
    records.sort(key=lambda r: r.first_observed_at, reverse=True)

    recommendations = []
    for r in records:
        evaluation = evaluate(r)
        recommendations.append({
            "evidence_id": r.evidence_id,
            "category": r.category,
            "summary": r.summary,
            "severity": r.severity,
            "first_observed_at": r.first_observed_at,
            "feedback_status": r.feedback_status,
            "outcome_status": r.outcome_status,
            "outcome_source": r.outcome_source,
            "evaluation_status": evaluation["status"],
        })

    return {
        "canonical_customer_id": canonical_customer_id,
        "recommendation_count": len(recommendations),
        "recommendations": recommendations,
    }

"""Bounded, deterministic customer context for AI/recommendation consumption — Phase 28.

This is NOT an LLM call and generates NO narrative text — it assembles a
small, capped, fully-sourced dict from real profile/timeline/evidence data
only. A future LLM-facing feature may format this dict into a prompt; this
module's job stops at "produce a bounded, truthful, traceable fact sheet,"
exactly Part 5's "no hallucinated facts" requirement. Every field here
traces back to build_customer_profile()/build_customer_timeline() or a real
learning-evidence record — nothing is computed or guessed here.
"""
from __future__ import annotations

from typing import Any

from agent_core.customer_history.profile import build_customer_profile
from agent_core.customer_history.timeline import build_customer_timeline

MAX_RECENT_EVENTS = 10
MAX_PRIOR_RECOMMENDATIONS = 10


def _prior_recommendations(customer_key: str) -> list[dict[str, Any]]:
    """Phase 23-26 evidence linked to this customer_key. Honestly expected
    to be empty for almost every customer today: existing recommendation
    evidence is portfolio-level (e.g. "Review these accounts: A, B, C"), not
    single-customer-scoped, so it was never safely attributable to one
    customer_key at write time (see evidence_store.py's customer_key field
    docstring) — this only returns records a caller has ALREADY set
    evidence.customer_key on via a genuine single-customer recommendation,
    never a guess from free text."""
    try:
        from agent_core.learning.evidence_store import get_evidence_store

        store = get_evidence_store()
        matches = [r for r in store.list_all() if r.customer_key == customer_key]
        matches.sort(key=lambda r: r.first_observed_at, reverse=True)
        return [
            {
                "evidence_id": r.evidence_id,
                "category": r.category,
                "summary": r.summary,
                "first_observed_at": r.first_observed_at,
                "feedback_status": r.feedback_status,
                "outcome_status": r.outcome_status,
                "outcome_source": r.outcome_source,
            }
            for r in matches[:MAX_PRIOR_RECOMMENDATIONS]
        ]
    except Exception:
        return []


def build_customer_context(customer_key: str | None) -> dict[str, Any]:
    """Bounded context object. `recent_events` is capped at
    MAX_RECENT_EVENTS (most recent first) specifically so this can safely
    be handed to a future LLM prompt without dumping unrestricted historical
    data (Part 5's explicit requirement) — full history remains available,
    unbounded, via build_customer_timeline() directly for any caller that
    genuinely needs it."""
    profile = build_customer_profile(customer_key)
    if not customer_key:
        return {"customer_key": None, "profile": profile, "recent_events": [], "prior_recommendations": []}

    timeline = build_customer_timeline(customer_key)
    recent_events = list(reversed(timeline))[:MAX_RECENT_EVENTS]

    return {
        "customer_key": customer_key,
        "display_name": profile["display_name"],
        "known_since": profile["first_seen"],
        "last_interaction": profile["last_seen"],
        "metrics": profile["metrics"],
        "source_records": profile["source_records"],
        "recent_events": recent_events,
        "prior_recommendations": _prior_recommendations(customer_key),
        "data_completeness_note": profile["data_completeness_note"],
    }

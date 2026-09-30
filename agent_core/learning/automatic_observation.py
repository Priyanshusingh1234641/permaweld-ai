"""Automatic Outcome Observation — Phase 34.

Investigates whether a REAL, deterministic, defensible automatic outcome
signal exists for a given evidence record — never invents one. This module
NEVER claims SUCCESS/FAILURE (those require a real business-approved
causal rule that does not exist anywhere in this codebase — see
outcome_tracker.py's own long-standing per-category findings, unchanged by
this phase); it only ever records the neutral, honest OBSERVED status when
a genuinely later, real, dated business event exists for the SAME VERIFIED
canonical customer this evidence is scoped to.

Scope, deliberately narrow (re-verified this phase against the same
per-category gaps outcome_tracker.py already documented in Phase 23/24/26):

- category in {"sales", "sales-intelligence"} AND customer_scope_status ==
  CUSTOMER_SCOPED: the ONLY case where a deterministic, non-text-matching
  linkage is possible today — via the customer's own real Customer 360
  timeline (agent_core.customer_identity.customer_360), checking for a
  real SALE/INVOICE event dated strictly after the recommendation was
  first observed. No product-level matching is attempted: evidence records
  carry no structured `product` field (only free-text `summary`), and
  matching a product name out of that text would be exactly the "loose
  substring matching" Phase 34 Part 8 explicitly forbids.
- Every other category (outstanding/stock-intelligence/quotation/
  command-center), or any GENERIC/UNRESOLVED-scoped record: reports
  NO_RELIABLE_OUTCOME_SOURCE. The same real data gaps outcome_tracker.py
  already found (no payment-date field in outstanding_data.xlsx; stale
  stock data; no quotation-to-sale linkage field) are unchanged by Phase
  33's identity population and are not re-litigated or worked around here.

Never attaches to MATCH_REVIEW_REQUIRED/CONFLICT/UNMATCHED — only ever
acts on a record whose customer_scope_status is already, structurally,
CUSTOMER_SCOPED (a status set exclusively by the real identity engine in
agent_core.customer_identity.service, never guessed here).
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from agent_core.learning.evidence_store import OBSERVED, LearningEvidenceRecord

NO_RELIABLE_OUTCOME_SOURCE = "NO_RELIABLE_OUTCOME_SOURCE"
SKIPPED_HUMAN_OUTCOME_EXISTS = "SKIPPED_HUMAN_OUTCOME_EXISTS"
ALREADY_RECORDED = "ALREADY_RECORDED"

_ELIGIBLE_CATEGORIES = {"sales", "sales-intelligence"}


def _parse_date(ts: str | None) -> date | None:
    """Compares at DATE granularity only, deliberately — evidence
    timestamps (first_observed_at) are timezone-aware ISO datetimes, while
    real Customer 360 timeline event_date values are bare dates (see
    agent_core.customer_history.timeline._iso_date — no time, no
    timezone). Comparing raw datetimes would raise
    "can't compare offset-naive and offset-aware datetimes" for every real
    record; date-level comparison is also the semantically correct
    granularity here (a same-day sale genuinely can't be distinguished
    from the recommendation's own time-of-day, so same-day is treated as
    NOT yet "after")."""
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts).date()
    except ValueError:
        return None


def check_automatic_observation(record: LearningEvidenceRecord) -> dict[str, Any]:
    """Read-only — never mutates anything. Returns {"status": "OBSERVED",
    "reason": ..., "trigger_reference": ...} when a real, later, dated
    SALE/INVOICE event was found for this record's canonical customer, or
    {"status": "NO_RELIABLE_OUTCOME_SOURCE", "reason": ...} otherwise."""
    if record.customer_scope_status != "CUSTOMER_SCOPED" or not record.canonical_customer_id:
        return {
            "status": NO_RELIABLE_OUTCOME_SOURCE,
            "reason": (
                "This evidence is not attached to a VERIFIED canonical customer "
                f"(customer_scope_status={record.customer_scope_status!r}) — an automatic outcome is never "
                "attached to MATCH_REVIEW_REQUIRED, CONFLICT, UNMATCHED, or GENERIC evidence."
            ),
        }

    if record.category not in _ELIGIBLE_CATEGORIES:
        return {
            "status": NO_RELIABLE_OUTCOME_SOURCE,
            "reason": (
                f"No deterministic automatic outcome source exists for category {record.category!r} — "
                "see agent_core.learning.outcome_tracker's per-category findings (unchanged by this phase)."
            ),
        }

    recommendation_date = _parse_date(record.first_observed_at)
    if recommendation_date is None:
        return {"status": NO_RELIABLE_OUTCOME_SOURCE, "reason": "This evidence record has no parseable first_observed_at to compare against."}

    from agent_core.customer_identity.customer_360 import build_customer_360

    c360 = build_customer_360(record.canonical_customer_id)
    timeline = c360.get("historical_activity_timeline", [])
    if not isinstance(timeline, list):
        timeline = []

    qualifying = []
    for event in timeline:
        if event.get("event_type") not in ("SALE", "INVOICE") or not event.get("event_date"):
            continue
        event_date = _parse_date(event["event_date"])
        if event_date is not None and event_date > recommendation_date:
            qualifying.append(event)

    if not qualifying:
        return {
            "status": NO_RELIABLE_OUTCOME_SOURCE,
            "reason": "No real SALE/INVOICE event has been observed for this customer since this recommendation was made yet.",
        }

    latest = sorted(qualifying, key=lambda e: e["event_date"])[-1]
    trigger_reference = f"{latest['event_type']}|{latest.get('source')}|{latest.get('source_reference')}|{latest['event_date']}"
    return {
        "status": OBSERVED,
        "reason": (
            f"A real {latest['event_type']} event was observed for this customer on {latest['event_date']} "
            f"(source: {latest.get('source')}), after this recommendation was first made on "
            f"{record.first_observed_at}. This does NOT establish that the recommendation caused the "
            "activity — no causal attribution is made."
        ),
        "trigger_reference": trigger_reference,
    }


def record_automatic_observation_if_new(evidence_id: str, store=None) -> dict[str, Any]:
    """Idempotent — only writes a new outcome_history entry when the
    deterministic trigger_reference differs from the last automatic entry
    already recorded for this evidence (duplicate protection). Never
    overwrites an existing HUMAN-recorded outcome."""
    from agent_core.learning.evidence_store import get_evidence_store

    store = store or get_evidence_store()
    record = store.get(evidence_id)
    if record is None:
        raise KeyError(f"Unknown evidence_id: {evidence_id}")

    if record.outcome_source == "human":
        return {
            "status": SKIPPED_HUMAN_OUTCOME_EXISTS,
            "reason": "A real human-recorded outcome already exists for this evidence — never overwritten by an automatic observation.",
        }

    result = check_automatic_observation(record)
    if result["status"] != OBSERVED:
        return result

    last_automatic = next((h for h in reversed(record.outcome_history) if h.get("source") == "automatic"), None)
    if last_automatic is not None and last_automatic.get("trigger_reference") == result["trigger_reference"]:
        return {"status": ALREADY_RECORDED, "reason": "This exact triggering event was already recorded — not duplicated."}

    updated = store.record_automatic_observation(evidence_id, result["reason"], result["trigger_reference"])
    return {"status": OBSERVED, "record": updated.to_dict()}


def run_automatic_observation_sweep(store=None) -> dict[str, Any]:
    """Phase 34 — the batch entry point: checks every REAL recommendation
    evidence record currently in the store and records a new automatic
    observation wherever check_automatic_observation() found one. Manually
    triggered (an MD-only API call), matching the existing precedent that
    evidence capture itself (/learning/evidence/capture-recommendations)
    is also manually triggered, not on a new scheduler — see this phase's
    report for why no new scheduler was introduced."""
    from agent_core.learning.evidence_store import get_evidence_store

    store = store or get_evidence_store()
    records = store.list_all("recommendation")

    counts = {OBSERVED: 0, ALREADY_RECORDED: 0, SKIPPED_HUMAN_OUTCOME_EXISTS: 0, NO_RELIABLE_OUTCOME_SOURCE: 0}
    for record in records:
        result = record_automatic_observation_if_new(record.evidence_id, store)
        counts[result["status"]] = counts.get(result["status"], 0) + 1

    return {"checked": len(records), "counts": counts}

"""Evaluation Engine — Phase 23, Part F; extended Phase 24, Step 7.

Combines a tracked evidence record's real feedback with outcome_tracker's
real outcome status to produce an honest evaluation status. Never claims
CORRECT/INCORRECT without a real, verified outcome behind it.

Phase 24: outcome_tracker.check_outcome() can now return a real
human-recorded SUCCESS/FAILURE/INCONCLUSIVE (Step 5's manual outcome
mechanism) — that IS real outcome evidence (a human explicitly stating
what happened), so this is the one and only path CORRECT/INCORRECT/
PARTIALLY_CORRECT become reachable. Mapping is direct and non-inventive:
a human-reported SUCCESS means the recommendation's real-world result was
good, i.e. the recommendation was CORRECT advice; FAILURE means
INCORRECT; INCONCLUSIVE maps to INCONCLUSIVE exactly. No automatic
outcome source exists for any category today (outstanding/stock/sales/
quotation — see outcome_tracker.py), so absent a real manual entry,
evaluation still resolves to INSUFFICIENT_DATA/PENDING exactly as in
Phase 23 — nothing here treats acceptance, viewing, or elapsed time as
evidence of correctness.
"""
from __future__ import annotations

from typing import Any

from agent_core.learning.evidence_store import FAILURE, INCONCLUSIVE as MANUAL_INCONCLUSIVE, OBSERVED, SUCCESS, LearningEvidenceRecord
from agent_core.learning.outcome_tracker import DATA_NOT_AVAILABLE, INSUFFICIENT_DATA, OUTCOME_PENDING, check_outcome

CORRECT = "CORRECT"
INCORRECT = "INCORRECT"
PARTIALLY_CORRECT = "PARTIALLY_CORRECT"
INCONCLUSIVE = "INCONCLUSIVE"
PENDING = "PENDING"

_MANUAL_OUTCOME_TO_EVALUATION = {
    SUCCESS: CORRECT,
    FAILURE: INCORRECT,
    MANUAL_INCONCLUSIVE: INCONCLUSIVE,
}


def evaluate(record: LearningEvidenceRecord) -> dict[str, Any]:
    outcome = check_outcome(record)
    status = outcome["status"]

    if outcome.get("source") == "human" and status in _MANUAL_OUTCOME_TO_EVALUATION:
        return {"status": _MANUAL_OUTCOME_TO_EVALUATION[status], "reason": outcome["reason"], "source": "human"}

    # Phase 34 — a real automatic observation is real signal, but NEVER a
    # correctness verdict: it stays OBSERVED, its own terminal evaluation
    # bucket, distinct from CORRECT/INCORRECT/INCONCLUSIVE/PENDING. Never
    # conflated with "no data yet" (INSUFFICIENT_DATA/PENDING) either — an
    # OBSERVED example IS evaluable (see dataset.py/training_readiness.py's
    # evaluable-count logic), it just isn't a claim about correctness.
    if outcome.get("source") == "automatic" and status == OBSERVED:
        return {"status": OBSERVED, "reason": outcome["reason"], "source": "automatic"}

    if status == INSUFFICIENT_DATA:
        return {"status": INSUFFICIENT_DATA, "reason": outcome["reason"]}
    if status == DATA_NOT_AVAILABLE:
        return {"status": DATA_NOT_AVAILABLE, "reason": outcome["reason"]}
    if status == OUTCOME_PENDING:
        return {"status": PENDING, "reason": outcome["reason"]}

    # Unreachable with the current outcome_tracker (every non-manual path
    # returns one of the 3 statuses above) — left as an explicit,
    # non-silent fallback rather than assuming a mapping for a status this
    # function has never seen.
    return {"status": INCONCLUSIVE, "reason": "Outcome data exists but this evaluation engine has no rule for it yet."}

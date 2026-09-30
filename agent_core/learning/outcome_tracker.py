"""Outcome Tracker — Phase 23, Part D.

Determines whether a REAL business outcome exists to check a piece of
tracked evidence against. This module does not compute an outcome itself
— it only reports whether the data needed to determine one exists at all,
per category, and why not when it doesn't.

Verified this phase (Phase 23) and re-verified/extended this phase
(Phase 24), per category, before writing/extending this module:
- Outstanding: no payment-date/payment-history field exists anywhere in
  `outstanding_data.xlsx` (confirmed again this session, unchanged since
  Phase 11's Gap 4) — there is no way to check "did this customer's
  flagged balance actually get collected" without that field.
- Stock: `stock_data.xlsx` is stale (confirmed this session, last modified
  2026-06-29) — checking "did this reorder recommendation prevent a
  stockout" would require dispatch/stock data more current than what
  exists.
- Sales: no sales target exists (Phase 13/19/20, still unanswered) — there
  is no approved baseline to check a sales-related recommendation against.
- Quotation (Phase 24, Step 4): `data/quotations/quote_log.json` (read
  directly this session — 28 real entries) has no status, win/loss, or
  conversion field of any kind — quote_no/date/client/state/grand_total/
  file/created_at/saved_by only. No linkage from a quotation to a later
  sales order exists anywhere. There is currently no recommendation of
  this category at all (build_recommendation_feed() dispatches no
  quotation agent), so this is documented for when one exists, not acted
  on now.

None of the above are code gaps — they are real, evidenced data gaps.
Automatic evaluation is never forced to paper over them.

Phase 24, Step 5 exception: a REAL human (MD) can manually record what
actually happened via record_manual_outcome() — that is the one and only
way SUCCESS/FAILURE/INCONCLUSIVE can appear below. This function still
never computes one itself.
"""
from __future__ import annotations

from typing import Any

from agent_core.learning.evidence_store import LearningEvidenceRecord

INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
OUTCOME_PENDING = "OUTCOME_PENDING"
DATA_NOT_AVAILABLE = "DATA_NOT_AVAILABLE"

# Phase 26 — a record is not yet evaluable while check_outcome() reports
# either of these; only a real terminal status (today, only ever a real
# human-recorded SUCCESS/FAILURE/INCONCLUSIVE) counts as evaluable. Public
# here (not training_readiness.py's own private copy) so any module
# needing this exact rule imports one shared definition, never a
# re-derived one.
NOT_YET_EVALUABLE = {INSUFFICIENT_DATA, OUTCOME_PENDING}

_CATEGORY_REASONS = {
    "outstanding": "No payment-date/payment-history field exists in the outstanding data source — cannot verify whether a flagged balance was actually collected.",
    "stock-intelligence": "Current stock/dispatch data is stale — cannot verify whether a reorder recommendation had a real effect.",
    "stock": "Current stock/dispatch data is stale — cannot verify whether a reorder recommendation had a real effect.",
    "sales-intelligence": "No approved sales target or baseline exists — cannot verify whether a sales-related recommendation was 'successful'.",
    "sales": "No approved sales target or baseline exists — cannot verify whether a sales-related recommendation was 'successful'.",
    "quotation": "quote_log.json has no status/win-loss/conversion field and no linkage to a later sales order — cannot verify a quotation recommendation's outcome.",
}


def check_outcome(record: LearningEvidenceRecord) -> dict[str, Any]:
    """Returns the real, current outcome status for one evidence record.
    Checks a real human-recorded manual outcome FIRST (Phase 24) — that is
    real evidence and takes priority over the automatic "no data source"
    reasoning below. Absent that, this function only ever determines
    whether AUTOMATIC outcome data exists, never computes one itself."""
    if record.outcome_source == "human" and record.outcome_status:
        return {
            "status": record.outcome_status,
            "source": "human",
            "reason": record.outcome_note or f"Manually recorded by {record.outcome_recorded_by or 'an MD user'}.",
        }

    # Phase 34 — a real, deterministic automatic observation (see
    # agent_core.learning.automatic_observation). This is real evidence too
    # (a later, real, dated business event actually occurred) but is never
    # a correctness verdict — evaluation.py keeps OBSERVED entirely
    # separate from CORRECT/INCORRECT/INCONCLUSIVE for exactly that reason.
    if record.outcome_source == "automatic" and record.outcome_status:
        return {
            "status": record.outcome_status,
            "source": "automatic",
            "reason": record.outcome_note or f"Automatically observed by {record.outcome_recorded_by or 'the system'}.",
        }

    reason = _CATEGORY_REASONS.get(record.category or "")
    if reason is not None:
        return {"status": INSUFFICIENT_DATA, "reason": reason}

    if record.feedback_status in ("NEW", "VIEWED"):
        return {
            "status": INSUFFICIENT_DATA,
            "reason": "No real feedback (accepted/rejected) has been recorded for this recommendation yet.",
        }

    # A real decision (ACCEPTED/REJECTED) was recorded, and the category
    # isn't one of the known no-outcome-data categories above — but this
    # project has no other real AUTOMATIC outcome source today for any
    # recommendation category. Honest default: pending, not fabricated. A
    # real MD user can still close this out manually (see Step 5 above).
    return {
        "status": OUTCOME_PENDING,
        "reason": "Feedback was recorded, but no automatic outcome-verification data source exists yet for this category — a real MD user may record what actually happened.",
    }

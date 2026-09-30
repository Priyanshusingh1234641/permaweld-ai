"""Deterministic event priority — Phase 5 Part 8.

Priority is computed from verified factors only — risk category (from the
finding's own severity, already a real, existing field on every agent's
findings — see AgentResult.findings), amount (where present, a real
number from the agent), and data quality (see insight_combiner.py's
DataQuality). No new, invented scoring model — this combines fields that
already exist rather than introducing a fresh "priority algorithm."
"""
from __future__ import annotations

from typing import Any

PRIORITY_ORDER = ["low", "normal", "high", "urgent"]

# A finding severity ("low"/"medium"/"high"/"critical" — the vocabulary
# already used across every Phase 2-4 agent's findings) maps to an
# AutomationEvent priority ("low"/"normal"/"high"/"urgent" — Phase 1's
# vocabulary). Two different vocabularies exist in this codebase already;
# this is the one explicit translation table between them, not a new scale.
SEVERITY_TO_PRIORITY: dict[str, str] = {
    "low": "low",
    "info": "low",
    "medium": "normal",
    "high": "high",
    "critical": "urgent",
}

# An amount at or above this is escalated by one priority step, regardless
# of the finding's own severity label — reuses the same threshold
# FinancialAgent/OutstandingAgent already use for "this amount alone is
# significant," not a new number.
from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS  # noqa: E402

AMOUNT_ESCALATION_THRESHOLD = DEFAULT_THRESHOLDS.OUTSTANDING_AGING_CRITICAL_AMOUNT


def compute_priority(finding: dict[str, Any], data_quality: str | None = None) -> str:
    """Deterministic — same inputs always produce the same output.

    Factors, in order:
      1. finding['severity'] -> base priority via SEVERITY_TO_PRIORITY.
      2. finding['value'], if numeric and >= AMOUNT_ESCALATION_THRESHOLD,
         escalates by one step.
      3. data_quality == "LOW" caps the result at "normal" — a low-quality
         signal should never page someone as "urgent" on its own.
    """
    severity = str(finding.get("severity", "low")).lower()
    priority = SEVERITY_TO_PRIORITY.get(severity, "low")

    value = finding.get("value")
    if isinstance(value, (int, float)) and abs(value) >= AMOUNT_ESCALATION_THRESHOLD:
        idx = min(PRIORITY_ORDER.index(priority) + 1, len(PRIORITY_ORDER) - 1)
        priority = PRIORITY_ORDER[idx]

    if data_quality == "LOW":
        cap_idx = PRIORITY_ORDER.index("normal")
        if PRIORITY_ORDER.index(priority) > cap_idx:
            priority = "normal"

    return priority


def highest_priority(priorities: list[str]) -> str:
    if not priorities:
        return "low"
    return max(priorities, key=lambda p: PRIORITY_ORDER.index(p) if p in PRIORITY_ORDER else 0)

"""Daily Outstanding Status — Smart Features Phase 3.

Per the explicit Phase 3 instruction: audit existing thresholds before
defining any CRITICAL/HIGH/MEDIUM/LOW status, and reuse them if they
already exist rather than inventing a new aggregate formula.

Audit result: `OutstandingAgent`'s own `AgentResult.risk_level` field
already IS a real, existing, deterministic 4-tier (LOW/MEDIUM/HIGH/
CRITICAL) classification — `OutstandingAgent._run()` sets it to the worst
severity found across `_shared_outstanding_risk.classify_client_risk()`'s
per-client output (see outstanding_agent.py's RISK_ANALYSIS branch: `worst
= max((c["risk"] for c in client_risk), key=SEVERITY_ORDER.index, ...)`).
No new threshold, formula, or aggregate rule was defined for Phase 3 — this
module only extracts and labels that existing field.
"""
from __future__ import annotations

from typing import Any


def get_daily_outstanding_status(outstanding_agent_result: dict[str, Any]) -> dict[str, Any]:
    risk_level = outstanding_agent_result.get("risk_level")
    if not risk_level:
        return {"status": "DATA_NOT_AVAILABLE"}

    return {
        "status": str(risk_level).upper(),
        "source": (
            "OutstandingAgent.risk_level — the worst individual client risk "
            "classification from agent_core.agents._shared_outstanding_risk."
            "classify_client_risk() (escalated to CRITICAL if a client's total "
            "pending meets or exceeds OUTSTANDING_AGING_CRITICAL_AMOUNT, Rs "
            "500,000). Reused directly — no new aggregate threshold was defined "
            "for this status."
        ),
    }

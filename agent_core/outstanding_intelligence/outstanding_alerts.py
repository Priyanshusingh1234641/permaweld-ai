"""Read-only Outstanding Intelligence alerts — Smart Features Phase 3.

Every alert here is derived from a value OutstandingAgent (or the existing
`monitoring_thresholds.OUTSTANDING_AGING_CRITICAL_AMOUNT` constant, reused
verbatim) already computes — nothing is invented. In particular, the
"critical client" alert is not a new detection rule: it republishes
OutstandingAgent's own `findings` entries (the exact `clients_at_critical_risk`
finding it already generates) in this module's alert shape.

READ ONLY: nothing here sends a message, executes a payment, or modifies a
business record. See SMART_PHASE3_IMPLEMENTATION_REPORT.md's Automation
Safety section.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS


def build_intelligence_alerts(outstanding_agent_result: dict[str, Any]) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc).isoformat()
    data = outstanding_agent_result.get("data") or {}

    # OutstandingAgent's own findings (e.g. clients_at_critical_risk) — reused
    # verbatim, not a new detection rule.
    for finding in outstanding_agent_result.get("findings") or []:
        alerts.append({
            "type": finding.get("type", "outstanding_finding"),
            "severity": str(finding.get("severity", "medium")).upper(),
            "source": "OutstandingAgent.findings (existing, deterministic)",
            "timestamp": now,
            "explanation": finding.get("message", ""),
        })

    # Aging reconciliation — OutstandingAgent's own existing check
    # (aging_analysis.reconciles_with_total), never silently forced to agree.
    aging_analysis = data.get("aging_analysis") or {}
    if aging_analysis.get("status") != "DATA_NOT_AVAILABLE" and aging_analysis.get("reconciles_with_total") is False:
        alerts.append({
            "type": "aging_reconciliation_issue",
            "severity": "HIGH",
            "source": "OutstandingAgent.aging_analysis.reconciles_with_total",
            "timestamp": now,
            "explanation": (
                "The sum of aging buckets does not match the authoritative total "
                "outstanding figure. Values were NOT modified to force agreement — "
                "this is reported, not hidden."
            ),
        })

    # High overdue amount — reuses the EXISTING OUTSTANDING_AGING_CRITICAL_AMOUNT
    # threshold (monitoring_thresholds.py), not a new one invented for this alert.
    overdue_analysis = data.get("overdue_analysis") or {}
    overdue_90_plus = overdue_analysis.get("overdue_90_plus_days")
    if isinstance(overdue_90_plus, (int, float)) and overdue_90_plus >= DEFAULT_THRESHOLDS.OUTSTANDING_AGING_CRITICAL_AMOUNT:
        alerts.append({
            "type": "high_overdue_amount",
            "severity": "HIGH",
            "source": (
                "OutstandingAgent.overdue_analysis, threshold reused from "
                f"monitoring_thresholds.OUTSTANDING_AGING_CRITICAL_AMOUNT "
                f"(Rs {DEFAULT_THRESHOLDS.OUTSTANDING_AGING_CRITICAL_AMOUNT:,.0f})"
            ),
            "timestamp": now,
            "explanation": (
                f"Rs {overdue_90_plus:,.0f} is outstanding in the 90+ day aging buckets, "
                "at or above the existing critical-amount threshold."
            ),
        })

    return alerts

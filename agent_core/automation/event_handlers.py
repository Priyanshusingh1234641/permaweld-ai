"""Translates BusinessMonitoringAgent findings into AutomationEvents —
Phase 5 Part 12.

This is the ONLY place that reads BusinessMonitoringAgent's finding shape
to decide "this is worth raising as an event." It does not itself dispatch
anything or run any agent — it only constructs AutomationEvent objects.
Nothing in this codebase calls these functions automatically in production;
they are invoked explicitly by a test/manual caller (see
fastapi_service/routers/agent_core_test.py's /events/test endpoint) or by
future, explicitly-wired code — never by BusinessMonitoringAgent itself,
which remains a pure analysis agent with no knowledge that events exist.
"""
from __future__ import annotations

from typing import Any

from agent_core.automation.automation_event import AutomationEvent
from agent_core.automation.event_types import EventType
from agent_core.automation.trigger_types import TriggerType
from agent_core.base.agent_result import AgentResult

# BusinessMonitoringAgent finding "type" -> EventType. Only findings that
# actually appear in that agent's code are mapped — see
# agent_core/agents/business_monitoring_agent.py for the source of each.
FINDING_TYPE_TO_EVENT: dict[str, EventType] = {
    "revenue_drop": EventType.SALES_DROP,
    "outstanding_aging_critical": EventType.OUTSTANDING_RISK,
    "clients_at_critical_risk": EventType.OUTSTANDING_RISK,
    "out_of_stock_high": EventType.LOW_STOCK,
    "low_stock_elevated": EventType.LOW_STOCK,
    "excess_stock_elevated": EventType.INVENTORY_RISK,
    "monthly_revenue_drop": EventType.SALES_DROP,
    "customer_concentration": EventType.SALES_DROP,
    "product_concentration": EventType.SALES_DROP,
    "business_risk": EventType.FORECAST_RISK,
}


def events_from_business_monitoring_result(
    result: AgentResult,
    trigger_type: TriggerType,
    source: str = "business_monitoring_agent",
) -> list[AutomationEvent]:
    """Builds one AutomationEvent per finding whose type is mapped above.
    Findings with no mapping are skipped, not guessed at — see
    EVENT_ROUTING_MAP.md for the full, explicit list.
    """
    events: list[AutomationEvent] = []
    for finding in result.findings:
        finding_type = finding.get("type")
        event_type = FINDING_TYPE_TO_EVENT.get(finding_type)
        if event_type is None:
            continue
        events.append(AutomationEvent(
            event_type=trigger_type,
            domain_event_type=event_type,
            source=f"{source}.{finding.get('signal', finding_type)}",
            payload={"finding": finding},
            priority=_priority_from_finding(finding),
        ))
    return events


def _priority_from_finding(finding: dict[str, Any]) -> str:
    severity = finding.get("severity")
    if severity == "high":
        return "high"
    if severity == "medium":
        return "normal"
    return "low"

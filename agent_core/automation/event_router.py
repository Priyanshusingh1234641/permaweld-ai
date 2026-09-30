"""Deterministic EventType -> agent workflow routing.

Explicit, static, config-shaped — no LLM ever chooses which agents run for
an event. See EVENT_ROUTING_MAP.md for the human-readable version of this
same table with rationale for each mapping.

Each workflow is an ORDERED list of agent_ids. Order matters: agents run
sequentially (agent_core/orchestration/multi_agent_orchestrator.py), and a
later agent's context can be enriched with an earlier agent's findings
(e.g. SalesIntelligenceAgent's revenue-drop finding informs what
ForecastingAgent is asked to check). This is NOT parallel/graph execution —
deliberately simple, per "keep it local and deterministic."
"""
from __future__ import annotations

from agent_core.automation.event_types import EventType

# EventType -> ordered agent_id workflow. Every agent_id here is one of the
# 7 agents registered by agent_core/integrations/registration.py
# (register_phase2_agents) — confirmed to exist, not aspirational.
EVENT_WORKFLOWS: dict[EventType, list[str]] = {
    # SALES_DROP -> SalesIntelligenceAgent -> ForecastingAgent -> FinancialAgent
    # -> Combined Insight (per Phase 5 Part 3's explicit example).
    EventType.SALES_DROP: [
        "sales_intelligence_agent", "forecasting_agent", "financial_agent",
    ],
    # LOW_STOCK -> InventoryAgent -> ForecastingAgent -> Reorder Recommendation.
    EventType.LOW_STOCK: [
        "inventory_agent", "forecasting_agent",
    ],
    # EXCESS_STOCK — same agents as LOW_STOCK (both are InventoryAgent
    # findings that benefit from ForecastingAgent's real dispatch-velocity
    # ranking), different event semantics.
    EventType.EXCESS_STOCK: [
        "inventory_agent", "forecasting_agent",
    ],
    # INVENTORY_RISK — the composite BusinessMonitoringAgent signal; same
    # underlying agents as LOW_STOCK/EXCESS_STOCK.
    EventType.INVENTORY_RISK: [
        "inventory_agent", "forecasting_agent",
    ],
    # OUTSTANDING_RISK -> OutstandingAgent -> FinancialAgent -> Collection
    # Priority (per Phase 5 Part 3's explicit example).
    EventType.OUTSTANDING_RISK: [
        "outstanding_agent", "financial_agent",
    ],
    # FINANCIAL_ANOMALY — FinancialAgent's own anomaly detection already
    # covers revenue and outstanding-aging; OutstandingAgent adds the
    # authoritative per-client breakdown FinancialAgent doesn't compute
    # itself (see PHASE2_5_COMPLETION_REPORT.md for why FinancialAgent
    # already prefers the corrected outstanding source).
    EventType.FINANCIAL_ANOMALY: [
        "financial_agent", "outstanding_agent",
    ],
    # FORECAST_RISK -> ForecastingAgent -> FinancialAgent (cross-checks the
    # forecast's trend_projection risks against real current financial data).
    EventType.FORECAST_RISK: [
        "forecasting_agent", "financial_agent",
    ],
}

# Generic event types have no default workflow — the caller must specify
# which agents to run via the event payload's "agents" key. Enforced by
# event_router.resolve_workflow() below, not silently defaulted to "run
# everything" (which would NOT be deterministic/explicit routing).
GENERIC_EVENT_TYPES = {EventType.MANUAL_EVENT, EventType.SCHEDULED_EVENT, EventType.TEST_EVENT}


class UnroutableEventError(Exception):
    pass


def resolve_workflow(event_type: EventType, payload: dict | None = None) -> list[str]:
    """Returns the ordered agent_id list for an event. For generic event
    types, the payload must supply its own "agents" list explicitly —
    there is no default "run everything" fallback."""
    if event_type in EVENT_WORKFLOWS:
        return list(EVENT_WORKFLOWS[event_type])
    if event_type in GENERIC_EVENT_TYPES:
        agents = (payload or {}).get("agents")
        if not agents or not isinstance(agents, list):
            raise UnroutableEventError(
                f"{event_type.value} has no default workflow — payload must include "
                "an explicit 'agents' list."
            )
        return list(agents)
    raise UnroutableEventError(f"No routing defined for event type: {event_type}")

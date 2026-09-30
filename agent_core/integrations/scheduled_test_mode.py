"""Scheduled Test Mode — Phase 5 Part 6.

    Run monitoring workflow (BusinessMonitoringAgent)
            |
    Generate event(s) (agent_core/automation/event_handlers.py)
            |
    Run Multi-Agent Workflow (agent_core/orchestration/multi_agent_orchestrator.py)
            |
    Log Result (agent_core/integrations/activity_logging.py)

This function calls NO notification/messaging code anywhere
(utils/whatsapp_sender.py and report_sender.py are never imported by this
module or anything it calls), executes NO write action, and modifies NO
production data — every agent it runs is one of the confirmed read-only
agents from Phase 2-4. It uses `TriggerType.SCHEDULED_TEST_TRIGGER`
specifically so it can never be mistaken for a real scheduled firing (see
agent_core/automation/trigger_types.py's docstring on that value) — this
function is NOT called by server/src/services/scheduler.ts and nothing
wires it there in this phase.
"""
from __future__ import annotations

from typing import Any

from agent_core.automation.event_handlers import events_from_business_monitoring_result
from agent_core.automation.trigger_types import TriggerType
from agent_core.base.agent_context import AgentContext
from agent_core.integrations.activity_logging import build_activity_log, persist_activity_log
from agent_core.orchestration.multi_agent_orchestrator import MultiAgentOrchestrator
from agent_core.registry.agent_registry import AgentRegistry, get_registry


def run_scheduled_test(registry: AgentRegistry | None = None, persist_logs: bool = False) -> dict[str, Any]:
    """Runs the full monitor -> event -> workflow -> log chain once, using
    SCHEDULED_TEST_TRIGGER throughout. persist_logs defaults to False so
    calling this repeatedly (e.g. from a test suite) does not accumulate
    entries in data/agent_reports/ — set True only for an intentional,
    reviewed dry run.
    """
    from agent_core.agents.business_monitoring_agent import BusinessMonitoringAgent

    reg = registry or get_registry()

    monitoring_result = BusinessMonitoringAgent().execute(
        AgentContext(trigger=TriggerType.SCHEDULED_TEST_TRIGGER.value, input_data={})
    )

    events = events_from_business_monitoring_result(
        monitoring_result, TriggerType.SCHEDULED_TEST_TRIGGER, source="scheduled_test_mode"
    )

    orchestrator = MultiAgentOrchestrator(reg)
    workflow_results = []
    log_entries = []

    for event in events:
        workflow_result = orchestrator.run(event)
        workflow_results.append(workflow_result)

        log = build_activity_log(
            agent_name="multi_agent_orchestrator",
            trigger=TriggerType.SCHEDULED_TEST_TRIGGER.value,
            context_summary=f"domain_event_type={event.domain_event_type.value if event.domain_event_type else None}",
            result=_workflow_result_as_agent_result(workflow_result),
        )
        log_entries.append(log.to_dict())
        if persist_logs:
            try:
                persist_activity_log(log)
            except OSError:
                pass

    return {
        "monitoring_result": monitoring_result.to_dict(),
        "events_generated": [e.to_dict() for e in events],
        "workflow_results": workflow_results,
        "activity_logs": log_entries,
        "notifications_sent": False,  # explicit, verifiable — never True from this path
        "actions_executed": False,
        "production_data_modified": False,
    }


def _workflow_result_as_agent_result(workflow_result: dict[str, Any]):
    """Adapts a MultiAgentOrchestrator dict result into the shape
    build_activity_log() expects (an AgentResult-like object) without
    introducing a new logging code path — reuses the exact same function
    every other agent's activity log goes through."""
    from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel

    status_map = {
        "SUCCESS": AgentStatus.SUCCESS,
        "PARTIAL_SUCCESS": AgentStatus.PARTIAL,
        "FAILED": AgentStatus.FAILED,
    }
    findings = []
    for cf in workflow_result.get("insight", {}).get("correlated_findings", []):
        findings.append(cf)
    return AgentResult(
        status=status_map.get(workflow_result.get("status"), AgentStatus.FAILED),
        summary=f"Workflow for event {workflow_result.get('event', {}).get('event_id')}: "
                f"{workflow_result.get('status')}, risk={workflow_result.get('overall_risk')}",
        data={"agent_ids": workflow_result.get("agent_ids", [])},
        findings=findings,
        recommendations=[
            workflow_result.get("approval_candidate", {}).get("recommended_action")
        ] if workflow_result.get("approval_candidate") else [],
        risk_level=RiskLevel(workflow_result.get("overall_risk", "low")),
        errors=workflow_result.get("warnings", []),
    )

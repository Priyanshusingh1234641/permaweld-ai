"""OPTIONAL, safe automation integration point.

server/src/services/scheduler.ts (the existing, live node-cron scheduler) is
NOT modified by this module and does not call anything here. This module
exists so a future phase CAN wire it in explicitly, once integration testing
is successful — per Phase 2 instructions: "Scheduled live execution must
remain disabled by default until integration testing is successful."

Diagram (as specified):

    Existing Scheduler (untouched)
            |
    Existing Job (untouched)
            |
    Optional Agent Core Trigger  <-- this module, not called by anything yet
            |
    AutomationEvent
            |
    Business Monitoring Agent

Only MANUAL_TRIGGER, TEST_TRIGGER, and (added Phase 5) SCHEDULED_TEST_TRIGGER
are allowed to actually run an agent through this module. SCHEDULE_TRIGGER,
EVENT_TRIGGER, and THRESHOLD_TRIGGER are recognized (for future use and for
constructing AutomationEvent records) but this module refuses to execute an
agent for them unless the caller passes `allow_unsafe_trigger=True`
explicitly — a deliberate speed bump so scheduled live execution cannot
happen by accident. SCHEDULED_TEST_TRIGGER exists specifically so Phase 5's
"what would a scheduled firing look like" tests never need that override —
see agent_core/automation/trigger_types.py's docstring on that value.
"""
from __future__ import annotations

from agent_core.automation.automation_event import AutomationEvent
from agent_core.automation.trigger_types import TriggerType
from agent_core.base.agent_context import AgentContext
from agent_core.base.agent_result import AgentResult, AgentStatus
from agent_core.operations.kill_switch import AutomationDisabledError, AutomationKillSwitch, get_kill_switch
from agent_core.orchestration.agent_dispatcher import AgentDispatcher
from agent_core.registry.agent_registry import AgentRegistry, get_registry

SAFE_TRIGGER_TYPES = {
    TriggerType.MANUAL_TRIGGER,
    TriggerType.TEST_TRIGGER,
    TriggerType.SCHEDULED_TEST_TRIGGER,
}


class TriggerNotAllowedError(Exception):
    pass


def run_agent_from_event(
    event: AutomationEvent,
    agent_id: str,
    registry: AgentRegistry | None = None,
    allow_unsafe_trigger: bool = False,
    kill_switch: AutomationKillSwitch | None = None,
) -> AgentResult:
    """Runs one registered agent in response to an AutomationEvent.

    Refuses to run for SCHEDULE_TRIGGER/EVENT_TRIGGER/THRESHOLD_TRIGGER
    unless allow_unsafe_trigger=True is passed explicitly — nothing in this
    codebase passes that today, so this function currently only ever
    actually executes for MANUAL_TRIGGER, TEST_TRIGGER, or
    SCHEDULED_TEST_TRIGGER.
    """
    errors = event.validate()
    if errors:
        return AgentResult(
            status=AgentStatus.FAILED,
            summary="Invalid AutomationEvent",
            errors=errors,
        )

    # Phase 7 Part 7 — kill switch, checked here too (defense in depth,
    # matching this codebase's existing pattern of re-checking safety
    # conditions at every entry point rather than just the one a caller
    # happens to use — see MultiAgentOrchestrator.run()'s identical check).
    try:
        (kill_switch or get_kill_switch()).check_automation_allowed()
    except AutomationDisabledError as exc:
        return AgentResult(status=AgentStatus.FAILED, summary="Blocked by automation kill switch", errors=[str(exc)])

    if event.event_type not in SAFE_TRIGGER_TYPES and not allow_unsafe_trigger:
        raise TriggerNotAllowedError(
            f"{event.event_type.value} is not enabled for live execution — only "
            "manual_trigger, test_trigger, and scheduled_test_trigger are allowed until "
            "integration testing is complete. Pass allow_unsafe_trigger=True to override "
            "(not recommended outside of explicit, reviewed testing)."
        )

    reg = registry or get_registry()
    dispatcher = AgentDispatcher(reg)
    context = AgentContext(
        trigger=event.event_type.value,
        input_data=event.payload,
        metadata={"automation_event_id": event.event_id, "source": event.source},
    )
    return dispatcher.dispatch_one(agent_id, context)


def make_test_trigger_event(source: str = "manual_test", payload: dict | None = None) -> AutomationEvent:
    """Convenience constructor for exercising this integration point safely."""
    return AutomationEvent(
        event_type=TriggerType.TEST_TRIGGER,
        source=source,
        payload=payload or {},
        priority="normal",
    )

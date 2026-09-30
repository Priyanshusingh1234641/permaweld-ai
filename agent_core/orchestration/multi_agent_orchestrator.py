"""Multi-Agent Orchestrator — Phase 5 Part 4.

    Receive AutomationEvent
            |
    Validate Event
            |
    Determine Agent Workflow (agent_core/automation/event_router.py — explicit,
            |                  no LLM chooses agents)
    Execute Agents in safe order (sequential, via AgentDispatcher — same
            |                     dispatcher every prior phase's agents use)
    Collect AgentResult objects
            |
    Handle agent failures (never abort the whole workflow — PARTIAL_SUCCESS)
            |
    Combine findings (agent_core/orchestration/insight_combiner.py)
            |
    Determine overall risk
            |
    Create an ApprovalCandidate (if warranted — always requires_human_review)

MUST NOT / DOES NOT: modify business data, trigger financial transactions,
trigger Tally writes, send external messages. It only dispatches the
already-existing, already-read-only agents (see each agent's own module
docstring for its individual read-only guarantee) and combines their
outputs. This class contains no write calls, no messaging calls, no Tally
calls anywhere in its own code.

Trigger safety: like agent_core/integrations/automation_trigger.py (Phase 3),
this refuses to run for anything other than MANUAL_TRIGGER, TEST_TRIGGER, or
SCHEDULED_TEST_TRIGGER unless allow_unsafe_trigger=True is passed explicitly
— nothing in this codebase passes that.
"""
from __future__ import annotations

from typing import Any

from agent_core.approvals.approval_candidate import ApprovalCandidate
from agent_core.approvals.approval_types import RiskCategory
from agent_core.automation.automation_event import AutomationEvent
from agent_core.automation.event_router import UnroutableEventError, resolve_workflow
from agent_core.automation.trigger_types import TriggerType
from agent_core.base.agent_context import AgentContext
from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel
from agent_core.operations.kill_switch import AutomationDisabledError, AutomationKillSwitch, get_kill_switch
from agent_core.operations.reliable_dispatcher import ReliableAgentDispatcher
from agent_core.operations.workflow_tracker import get_workflow_tracker
from agent_core.orchestration.agent_dispatcher import AgentDispatcher
from agent_core.orchestration.insight_combiner import combine_insights
from agent_core.registry.agent_registry import AgentRegistry, get_registry

SAFE_TRIGGER_TYPES = {
    TriggerType.MANUAL_TRIGGER,
    TriggerType.TEST_TRIGGER,
    TriggerType.SCHEDULED_TEST_TRIGGER,
}

_RISK_ORDER = [RiskLevel.LOW, RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL]
_RISK_TO_CATEGORY = {
    RiskLevel.LOW: RiskCategory.LOW,
    RiskLevel.MEDIUM: RiskCategory.MEDIUM,
    RiskLevel.HIGH: RiskCategory.HIGH,
    RiskLevel.CRITICAL: RiskCategory.CRITICAL,
}


class WorkflowTriggerNotAllowedError(Exception):
    pass


class MultiAgentOrchestrator:
    def __init__(
        self,
        registry: AgentRegistry | None = None,
        dispatcher: Any = None,
        kill_switch: AutomationKillSwitch | None = None,
    ) -> None:
        self._registry = registry or get_registry()
        # Phase 7: defaults to the resilient dispatcher (retry + circuit
        # breaker, agent_core/operations/reliable_dispatcher.py) instead of
        # the bare AgentDispatcher. Same dispatch_one()/dispatch_many()
        # interface and AgentResult return shape — every existing Phase 5/6
        # test that only exercises the SUCCESS/PARTIAL_SUCCESS/FAILED path
        # is unaffected; a caller (e.g. a unit test using synthetic agents)
        # may still inject a plain AgentDispatcher explicitly via this param.
        self._dispatcher = dispatcher or ReliableAgentDispatcher(self._registry)
        # Defaults to the real process-wide singleton (the only kill switch
        # that matters in production, since it's what an operator's
        # activate()/deactivate() call actually changes) — injectable so
        # tests can supply an isolated AutomationKillSwitch(state_dir=<temp>)
        # instead of ever touching data/agent_reports/automation_kill_switch.json.
        self._kill_switch = kill_switch or get_kill_switch()

    def run(self, event: AutomationEvent, allow_unsafe_trigger: bool = False) -> dict[str, Any]:
        """The single public entry point. Returns a plain dict (not an
        AgentResult — this represents a multi-agent workflow outcome, a
        superset of what one agent's result shape captures) with keys:
        status, event, agent_ids, agent_results (per-agent), succeeded,
        failed, insight, overall_risk, approval_candidate, warnings, errors.
        """
        # 0. Kill switch (Phase 7 Part 7). Checked before anything else — no
        # new automated workflow may start while automation is disabled.
        # Existing running work is untouched by this check (it only guards
        # the entry point of a NEW run() call).
        try:
            self._kill_switch.check_automation_allowed()
        except AutomationDisabledError as exc:
            return {
                "status": "BLOCKED",
                "errors": [str(exc)],
                "event": event.to_dict(),
            }

        run_id = get_workflow_tracker().start(
            domain_event_type=event.domain_event_type.value if event.domain_event_type else None,
            event_id=event.event_id,
        )
        result = self._run(event, allow_unsafe_trigger)
        get_workflow_tracker().finish(
            run_id, result.get("status", "FAILED"), data_quality=result.get("insight", {}).get("data_quality")
        )
        return result

    def _run(self, event: AutomationEvent, allow_unsafe_trigger: bool = False) -> dict[str, Any]:
        # 1. Validate Event
        event_errors = event.validate()
        if event_errors:
            return {
                "status": "FAILED",
                "errors": event_errors,
                "event": event.to_dict(),
            }

        if event.event_type not in SAFE_TRIGGER_TYPES and not allow_unsafe_trigger:
            raise WorkflowTriggerNotAllowedError(
                f"{event.event_type.value} is not enabled for live workflow execution — "
                "only manual_trigger, test_trigger, and scheduled_test_trigger are allowed. "
                "Pass allow_unsafe_trigger=True to override (not recommended outside of "
                "explicit, reviewed testing)."
            )

        # 2. Determine Agent Workflow
        try:
            agent_ids = resolve_workflow(event.domain_event_type, event.payload) if event.domain_event_type else (
                event.payload.get("agents") or []
            )
        except UnroutableEventError as exc:
            return {"status": "FAILED", "errors": [str(exc)], "event": event.to_dict()}

        if not agent_ids:
            return {
                "status": "FAILED",
                "errors": ["No agent workflow could be determined for this event."],
                "event": event.to_dict(),
            }

        # 3. Execute Agents in safe order (sequential)
        agent_results: dict[str, AgentResult] = {}
        succeeded: list[str] = []
        failed: list[str] = []
        unavailable_data: list[str] = []
        warnings: list[str] = []

        for agent_id in agent_ids:
            context = AgentContext(
                trigger=event.event_type.value,
                input_data=dict(event.payload),
                metadata={"automation_event_id": event.event_id, "workflow": agent_ids},
            )
            result = self._dispatcher.dispatch_one(agent_id, context)
            agent_results[agent_id] = result
            if result.status in (AgentStatus.SUCCESS, AgentStatus.PARTIAL):
                succeeded.append(agent_id)
                if result.status == AgentStatus.PARTIAL:
                    warnings.append(f"{agent_id} completed with partial data: {'; '.join(result.errors)}")
            elif result.status == AgentStatus.SKIPPED:
                unavailable_data.append(f"{agent_id}: skipped ({result.summary})")
            else:  # FAILED
                failed.append(agent_id)
                warnings.append(f"{agent_id} failed: {'; '.join(result.errors) or result.summary}")

        # 4. Combine findings (never hides which agents failed)
        insight = combine_insights(agent_results)

        # 5. Determine overall risk
        risk_levels = [r.risk_level for r in agent_results.values() if r.status != AgentStatus.SKIPPED]
        overall_risk = max(risk_levels, key=_RISK_ORDER.index) if risk_levels else RiskLevel.LOW

        # 6. Create an ApprovalCandidate — only when warranted (HIGH/CRITICAL
        # overall risk, or a correlated finding was produced). Always
        # requires_human_review (enforced by ApprovalCandidate itself).
        approval_candidate = self._maybe_create_candidate(event, agent_results, insight, overall_risk, succeeded)

        if not succeeded:
            status = "FAILED"
        elif failed or unavailable_data:
            status = "PARTIAL_SUCCESS"
        else:
            status = "SUCCESS"

        return {
            "status": status,
            "event": event.to_dict(),
            "agent_ids": agent_ids,
            "agent_results": {aid: r.to_dict() for aid, r in agent_results.items()},
            "succeeded_agents": succeeded,
            "failed_agents": failed,
            "unavailable_data": unavailable_data,
            "warnings": warnings,
            "insight": insight,
            "overall_risk": overall_risk.value,
            "approval_candidate": approval_candidate.to_dict() if approval_candidate else None,
        }

    @staticmethod
    def _maybe_create_candidate(
        event: AutomationEvent,
        agent_results: dict[str, AgentResult],
        insight: dict[str, Any],
        overall_risk: RiskLevel,
        succeeded: list[str],
    ) -> ApprovalCandidate | None:
        correlated = insight.get("correlated_findings", [])
        warrants_candidate = overall_risk in (RiskLevel.HIGH, RiskLevel.CRITICAL) or bool(correlated)
        if not warrants_candidate or not succeeded:
            return None

        recommendations: list[str] = []
        for r in agent_results.values():
            recommendations.extend(r.recommendations)
        for cf in correlated:
            recommendations.append(cf["message"])

        reason_parts = [f"Overall risk: {overall_risk.value}."]
        if correlated:
            reason_parts.append("Correlated finding(s): " + "; ".join(cf["type"] for cf in correlated))
        if insight.get("warnings"):
            reason_parts.append(f"{len(insight['warnings'])} data-source warning(s) attached — see insight.warnings.")

        return ApprovalCandidate(
            event_id=event.event_id,
            recommended_action=(
                recommendations[0] if recommendations else "Review the combined findings from this workflow."
            ),
            risk_level=_RISK_TO_CATEGORY[overall_risk],
            reason=" ".join(reason_parts),
            supporting_agents=succeeded,
        )

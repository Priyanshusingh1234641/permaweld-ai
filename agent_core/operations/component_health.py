"""Component-level health checks — Phase 7 Part 2 / Part 3.

Each check function below performs a REAL, lightweight, safe verification of
one existing automation component — never a hardcoded `True`, and never by
triggering an agent (per the explicit "Health checks should remain safe and
lightweight" / "Do NOT trigger agents merely to test health" instruction).

HealthStatus is intentionally a 4-value scale (HEALTHY/DEGRADED/FAILED/
UNKNOWN), matching the spec exactly:
  HEALTHY  — the component answered its check and everything inspected is as
             expected.
  DEGRADED — the component answered but something about it is not fully
             normal (e.g. some registered agents unavailable, elevated recent
             failure count, an open circuit breaker) — not broken, but worth
             attention.
  FAILED   — the check itself raised, or the component is structurally unable
             to do its job right now (e.g. the registry has zero agents).
  UNKNOWN  — the check could not be meaningfully performed (reserved for a
             component this process has no visibility into at all; none of
             the 6 required components hit this today, but the value exists
             per the spec rather than being dropped).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable


class HealthStatus(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    FAILED = "failed"
    UNKNOWN = "unknown"


@dataclass
class ComponentHealth:
    component: str
    status: HealthStatus
    checked_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    details: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "component": self.component,
            "status": self.status.value,
            "checked_at": self.checked_at.isoformat(),
            "details": self.details,
            "errors": self.errors,
        }


def _safe_check(component: str, fn: Callable[[], ComponentHealth]) -> ComponentHealth:
    """A check that itself raises is a FAILED component, not an unhandled
    exception into the caller — same "must never crash the caller" pattern
    agent_core/base/base_agent.py::execute() already uses for agents."""
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001
        return ComponentHealth(component=component, status=HealthStatus.FAILED, errors=[str(exc)])


# Phase 8: the frontend's AI Command Center needs each agent's name/
# description/capabilities to render a real agent card — no endpoint
# anywhere exposed this before (only agent_ids). Every agent's own module
# already carries this as static class/module attributes (agent_id,
# agent_name, description on the class; a capabilities-shaped constant at
# module level) — this only *reads* those existing values, never executes
# an agent, so it's additive observability, not new behavior. Capability
# constant names are NOT standardized across agents (confirmed by direct
# inspection): financial/outstanding/sales_intelligence use `CAPABILITIES`/
# `ALL_CAPABILITIES`, inventory uses `MODES`, business_monitoring uses
# `ENABLED_SIGNALS`, tally_agent has none (it exposes no configurable
# capability set) — checked in that priority order; an agent with none of
# these reports `capabilities: null`, never a guessed/fabricated list.
_CAPABILITY_ATTR_NAMES = ("CAPABILITIES", "ALL_CAPABILITIES", "MODES", "ENABLED_SIGNALS")


def _agent_details(agent_cls: type) -> dict[str, Any]:
    import sys

    module = sys.modules.get(agent_cls.__module__)
    capabilities: list[str] | None = None
    if module is not None:
        for attr_name in _CAPABILITY_ATTR_NAMES:
            value = getattr(module, attr_name, None)
            if isinstance(value, (set, frozenset, list, tuple)):
                capabilities = sorted(str(v) for v in value)
                break
    return {
        "agent_id": getattr(agent_cls, "agent_id", None),
        "agent_name": getattr(agent_cls, "agent_name", None),
        "description": getattr(agent_cls, "description", None),
        "capabilities": capabilities,
    }


def check_agent_registry() -> ComponentHealth:
    def _run() -> ComponentHealth:
        from agent_core.integrations.registration import register_phase2_agents
        from agent_core.registry.agent_registry import get_registry

        registry = register_phase2_agents(get_registry())  # idempotent, no agent is executed
        agents = registry.list_agents()
        if not agents:
            return ComponentHealth(
                component="agent_registry",
                status=HealthStatus.FAILED,
                errors=["no agents registered"],
            )
        expected = {
            "tally_agent", "financial_agent", "business_monitoring_agent",
            "inventory_agent", "outstanding_agent", "sales_intelligence_agent",
            "forecasting_agent",
        }
        missing = sorted(expected - set(agents))
        status = HealthStatus.DEGRADED if missing else HealthStatus.HEALTHY
        agent_details = []
        for agent_id in agents:
            agent_cls = registry.get(agent_id)
            if agent_cls is not None:
                agent_details.append(_agent_details(agent_cls))
        return ComponentHealth(
            component="agent_registry",
            status=status,
            details={
                "registered_agents": agents,
                "missing_expected_agents": missing,
                "agent_details": agent_details,
            },
        )

    return _safe_check("agent_registry", _run)


def check_event_router() -> ComponentHealth:
    def _run() -> ComponentHealth:
        from agent_core.automation.event_router import EVENT_WORKFLOWS, GENERIC_EVENT_TYPES
        from agent_core.automation.event_types import EventType

        routed = set(EVENT_WORKFLOWS.keys())
        all_types = set(EventType)
        unrouted_non_generic = sorted(
            t.value for t in (all_types - routed - GENERIC_EVENT_TYPES)
        )
        empty_workflows = sorted(et.value for et, agents in EVENT_WORKFLOWS.items() if not agents)
        errors = []
        if empty_workflows:
            errors.append(f"event types with an empty agent workflow: {empty_workflows}")
        status = HealthStatus.HEALTHY
        if unrouted_non_generic or empty_workflows:
            status = HealthStatus.DEGRADED
        return ComponentHealth(
            component="event_router",
            status=status,
            details={
                "routed_event_types": sorted(t.value for t in routed),
                "generic_event_types": sorted(t.value for t in GENERIC_EVENT_TYPES),
                "unrouted_event_types": unrouted_non_generic,
            },
            errors=errors,
        )

    return _safe_check("event_router", _run)


def check_multi_agent_orchestrator() -> ComponentHealth:
    def _run() -> ComponentHealth:
        from agent_core.orchestration.multi_agent_orchestrator import MultiAgentOrchestrator, SAFE_TRIGGER_TYPES
        from agent_core.registry.agent_registry import get_registry

        # Construct only — never call .run(), which would dispatch agents.
        orchestrator = MultiAgentOrchestrator(get_registry())
        has_run = callable(getattr(orchestrator, "run", None))
        status = HealthStatus.HEALTHY if has_run and SAFE_TRIGGER_TYPES else HealthStatus.FAILED
        return ComponentHealth(
            component="multi_agent_orchestrator",
            status=status,
            details={"safe_trigger_types": sorted(t.value for t in SAFE_TRIGGER_TYPES)},
        )

    return _safe_check("multi_agent_orchestrator", _run)


def check_approval_engine() -> ComponentHealth:
    def _run() -> ComponentHealth:
        from agent_core.approval.approval_engine import get_approval_engine
        from agent_core.approval.approval_rules import APPROVER_ROLES, VALID_TRANSITIONS

        engine = get_approval_engine()
        # A real, read-only call — list() is safe (no side effect beyond the
        # engine's own documented lazy-expiry check on existing records).
        records = engine.list()
        status = HealthStatus.HEALTHY if APPROVER_ROLES and VALID_TRANSITIONS else HealthStatus.FAILED
        return ComponentHealth(
            component="approval_engine",
            status=status,
            details={
                "pending_approvals": len([r for r in records if r.state.value == "pending"]),
                "total_tracked_approvals": len(records),
                "approver_roles": sorted(APPROVER_ROLES),
            },
        )

    return _safe_check("approval_engine", _run)


def check_safe_action_framework() -> ComponentHealth:
    def _run() -> ComponentHealth:
        from agent_core.actions.action_types import FORBIDDEN_ACTION_TYPES, SafeActionType
        from agent_core.actions.safe_action_registry import AVAILABLE_SAFE_ACTIONS, is_forbidden

        # Structural integrity check: no SafeActionType value may collide
        # with a forbidden action string, and every declared safe action
        # must have an availability entry. This is the real, cheap invariant
        # this component depends on — checking it costs nothing and executes
        # no action.
        errors = []
        for action in SafeActionType:
            if is_forbidden(action.value):
                errors.append(f"{action.value} is both a SafeActionType and forbidden")
            if action not in AVAILABLE_SAFE_ACTIONS:
                errors.append(f"{action.value} has no availability entry")
        status = HealthStatus.FAILED if errors else HealthStatus.HEALTHY
        return ComponentHealth(
            component="safe_action_framework",
            status=status,
            details={
                "safe_action_types": [a.value for a in SafeActionType],
                "forbidden_action_types": sorted(FORBIDDEN_ACTION_TYPES),
            },
            errors=errors,
        )

    return _safe_check("safe_action_framework", _run)


def check_activity_logging() -> ComponentHealth:
    def _run() -> ComponentHealth:
        from agent_core.integrations.activity_logging import DEFAULT_LOG_DIR, DEFAULT_LOG_FILE

        path = DEFAULT_LOG_DIR / DEFAULT_LOG_FILE
        # Lightweight availability check only: is the target directory
        # writable in principle (exists, or its parent exists and we are not
        # asked to create anything)? Never writes a probe entry — a health
        # check must not itself generate log noise.
        details: dict[str, Any] = {"log_path": str(path)}
        errors: list[str] = []
        status = HealthStatus.HEALTHY
        if path.exists():
            details["log_file_exists"] = True
            details["writable"] = _os_access_writable(path)
        else:
            details["log_file_exists"] = False
            parent = DEFAULT_LOG_DIR
            details["writable"] = _os_access_writable(parent) if parent.exists() else None
            if details["writable"] is False:
                status = HealthStatus.DEGRADED
                errors.append(f"{parent} is not writable")
        return ComponentHealth(component="activity_logging", status=status, details=details, errors=errors)

    return _safe_check("activity_logging", _run)


def _os_access_writable(path) -> bool:
    import os

    return os.access(path, os.W_OK)


ALL_CHECKS: dict[str, Callable[[], ComponentHealth]] = {
    "agent_registry": check_agent_registry,
    "event_router": check_event_router,
    "multi_agent_orchestrator": check_multi_agent_orchestrator,
    "approval_engine": check_approval_engine,
    "safe_action_framework": check_safe_action_framework,
    "activity_logging": check_activity_logging,
}

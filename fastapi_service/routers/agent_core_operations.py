"""Production Reliability / Automation Operations API — Phase 7 Part 10.

Same role-permission pattern every prior agent_core router already uses
(see agent_core_test.py / agent_core_approvals.py's own module docstrings):
FastAPI has no user-level auth of its own — Express's `requireAuth` +
`requireRole` is the real gate — `role` is forwarded in the body and
re-checked server-side here as defense in depth. Per Part 11 ("Only the role
with genuine operational authority may activate/deactivate the kill
switch"), every mutating endpoint here reuses `agent_core.approval.
approval_rules.APPROVER_ROLES` (`md`) — the same role Phase 6 already
established as the one with cross-desk administrative authority. No new
role is invented.

Path note: same GET/POST deviation Phase 5 and Phase 6 both made and
documented (`/events/test`, `/workflow/test`, `/approvals/list`,
`/approvals/{id}/get`) — every route here, reads included, is a POST that
takes `role` in the body, because FastAPI has no session/cookie of its own
to read a role from. Mounted at `/agent-core` (real functionality, not a
test harness) under an `/operations` sub-path.
"""
from __future__ import annotations

from typing import Any, Optional

from core import config  # noqa: F401
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agent_core.approval.approval_rules import APPROVER_ROLES

router = APIRouter()


class RoleOnlyRequest(BaseModel):
    role: str


class KillSwitchChangeRequest(BaseModel):
    role: str
    username: str
    reason: Optional[str] = None


def _require_operator(role: str) -> None:
    if role not in APPROVER_ROLES:
        raise HTTPException(status_code=403, detail=f"Role '{role}' does not have operational authority")


def _log(agent_name: str, trigger: str, context_summary: str, result_dict: dict[str, Any], status: str, error: str | None = None) -> None:
    from agent_core.integrations.activity_logging import persist_activity_log
    from agent_core.logging.agent_activity_models import AgentActivityLog

    log = AgentActivityLog(
        agent_name=agent_name,
        trigger=trigger,
        action=f"{agent_name}.{trigger}()",
        result=str(result_dict.get("active", status)),
        status=status,
        input_summary=context_summary,
        tools_used=[],
        decision_summary=str(result_dict.get("reason") or ""),
        risk_level="low",
        error=error,
    )
    try:
        persist_activity_log(log)
    except OSError:
        pass  # logging must never break the actual response


@router.post("/operations/health")
def automation_health(body: RoleOnlyRequest):
    _require_operator(body.role)
    from agent_core.operations.automation_health import get_automation_health

    return get_automation_health()


@router.post("/operations/automation-status")
def automation_status(body: RoleOnlyRequest):
    _require_operator(body.role)
    from agent_core.operations.automation_status import get_automation_status

    return get_automation_status()


class AutomationConfigChangeRequest(BaseModel):
    role: str
    username: str
    job_key: str
    enabled: bool


# Phase 64 — per-automation enable/disable. Every TypeScript scheduler
# (server/src/services/*Scheduler.ts) checks this before doing any real
# work, via the exact same role="md"/username="scheduler" trusted-internal-
# caller convention alertObservationScheduler.ts and
# collectionFollowupScheduler.ts already use for their own existing
# FastAPI calls — no new auth mechanism. Claude's own automation-control
# tool (agent_core/llm/tools.py) reads/writes the SAME store directly,
# in-process, never through this HTTP layer — this endpoint exists only
# for the Express/browser side.
@router.post("/operations/automation-config")
def automation_config(body: RoleOnlyRequest):
    _require_operator(body.role)
    from agent_core.operations.automation_config import get_automation_config_store

    return {"jobs": get_automation_config_store().list_all()}


@router.post("/operations/automation-config/set")
def automation_config_set(body: AutomationConfigChangeRequest):
    from agent_core.operations.automation_config import (
        UnauthorizedAutomationConfigChangeError,
        UnknownAutomationJobError,
        get_automation_config_store,
    )

    try:
        config = get_automation_config_store().set_enabled(body.job_key, body.enabled, body.role, body.username)
    except UnauthorizedAutomationConfigChangeError:
        raise HTTPException(status_code=403, detail=f"Role '{body.role}' cannot change automation configuration (md only)")
    except UnknownAutomationJobError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    _log("automation_config", "set_enabled", f"job_key={body.job_key} username={body.username}", {"active": config.enabled}, "success")
    return {"job_key": body.job_key, **config.to_dict()}


@router.post("/operations/kill-switch")
def kill_switch_status(body: RoleOnlyRequest):
    _require_operator(body.role)
    from agent_core.operations.kill_switch import get_kill_switch

    return get_kill_switch().status()


@router.post("/operations/kill-switch/activate")
def kill_switch_activate(body: KillSwitchChangeRequest):
    from agent_core.operations.kill_switch import UnauthorizedKillSwitchChangeError, get_kill_switch

    try:
        entry = get_kill_switch().activate(body.username, body.role, reason=body.reason)
    except UnauthorizedKillSwitchChangeError:
        raise HTTPException(status_code=403, detail=f"Role '{body.role}' cannot change the kill switch")
    _log("automation_kill_switch", "activate", f"username={body.username}", entry, "success")
    return get_kill_switch().status()


@router.post("/operations/kill-switch/deactivate")
def kill_switch_deactivate(body: KillSwitchChangeRequest):
    from agent_core.operations.kill_switch import UnauthorizedKillSwitchChangeError, get_kill_switch

    try:
        entry = get_kill_switch().deactivate(body.username, body.role, reason=body.reason)
    except UnauthorizedKillSwitchChangeError:
        raise HTTPException(status_code=403, detail=f"Role '{body.role}' cannot change the kill switch")
    _log("automation_kill_switch", "deactivate", f"username={body.username}", entry, "success")
    return get_kill_switch().status()


# ======================================================================
# Test-harness-only endpoint — mirrors the existing convention of
# agent_core_test.py's own /events/test, /workflow/test (synthetic,
# read-only-with-respect-to-business-data harnesses for exercising a real
# code path end to end). This one exists specifically so Phase 7's retry
# and circuit-breaker logic can be demonstrated live, through the real HTTP
# stack, WITHOUT registering a fake agent into the real AgentRegistry (which
# a real event workflow could then accidentally dispatch) and WITHOUT
# "triggering an agent merely to test health" (Part 3's explicit
# prohibition — this endpoint is not a health check, it is a deliberate,
# opt-in reliability demonstration). `fail_times` synthetic agent instances
# are constructed fresh per call, never touch any registered agent or any
# business data file, and are gated `md`-only like every other workflow-
# level endpoint in this router group.
# ======================================================================


class SimulateTransientFailureRequest(BaseModel):
    role: str
    fail_times: int = 1  # how many of the first N calls raise a transient error before succeeding
    agent_id: str = "test_transient_agent"


@router.post("/operations/test/simulate-transient-failure")
def simulate_transient_failure(body: SimulateTransientFailureRequest):
    if body.role != "md":
        raise HTTPException(status_code=403, detail=f"Role '{body.role}' is not permitted to run this test harness (md only)")

    from agent_core.base.agent_context import AgentContext
    from agent_core.base.agent_result import AgentResult, AgentStatus
    from agent_core.base.base_agent import BaseAgent
    from agent_core.operations.circuit_breaker import get_circuit_breaker_registry
    from agent_core.operations.failure_tracker import get_failure_tracker
    from agent_core.operations.reliable_dispatcher import ReliableAgentDispatcher
    from agent_core.registry.agent_registry import AgentRegistry

    remaining_failures = {"n": body.fail_times}

    class _TransientTestAgent(BaseAgent):
        agent_id = body.agent_id
        agent_name = "Transient Test Agent (harness only, never registered in production)"

        def run(self, context: AgentContext) -> AgentResult:
            if remaining_failures["n"] > 0:
                remaining_failures["n"] -= 1
                raise RuntimeError("service temporarily unavailable (simulated)")
            return AgentResult(status=AgentStatus.SUCCESS, summary="synthetic agent succeeded after simulated transient failures")

    scratch_registry = AgentRegistry()
    scratch_registry.register(body.agent_id, _TransientTestAgent)

    dispatcher = ReliableAgentDispatcher(
        scratch_registry,
        breaker_registry=get_circuit_breaker_registry(),
        failure_tracker=get_failure_tracker(),
        workflow_id="simulate-transient-failure-harness",
    )
    result = dispatcher.dispatch_one(body.agent_id, AgentContext(trigger="test_trigger", input_data={}))
    return result.to_dict()

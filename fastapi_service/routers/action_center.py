"""Management Action Center — Phase 38.

Thin router. All real composition lives in agent_core.action_center.service
(action proposal generation, identity-safety-gated customer resolution) and
the EXISTING agent_core.approval / agent_core.actions (Approval Center,
Safe Action Framework) — this router creates no parallel approval or
execution mechanism.

Business Intelligence is fetched by calling the Phase 37 route handler
(`business_intelligence.business_intelligence`) directly, in-process — the
exact same 5-minute cache (services/cache.get_or_set) that endpoint already
uses, so this router never re-dispatches the 4 underlying agents itself.

md-only, same pattern as agent_core_approvals.py: role/username come from
the request body (Express forwards them from the verified JWT — see
server/src/routes/actionCenter.routes.ts), re-checked here via
agent_core.action_center.service's own UnauthorizedActionCenterError /
agent_core.approval.approval_rules.can_approve, exactly like every other
router in this service.
"""
from __future__ import annotations

from typing import Any, Optional

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()


def _bi_result() -> dict[str, Any]:
    from routers.business_intelligence import business_intelligence

    return business_intelligence(canonical_customer_id=None)


def _log(trigger: str, actor: str, role: str, action_id: str, action_type: str, old_status: str | None, new_status: str, reason: str, error: str | None = None) -> None:
    from agent_core.integrations.activity_logging import persist_activity_log
    from agent_core.logging.agent_activity_models import AgentActivityLog

    log = AgentActivityLog(
        agent_name="action_center",
        trigger=trigger,
        action=f"action_center.{trigger}()",
        result=new_status,
        status="success" if error is None else "failed",
        input_summary=f"actor={actor} role={role} action_id={action_id} action_type={action_type} old_status={old_status} new_status={new_status}",
        decision_summary=reason,
        risk_level="low",
        error=error,
    )
    try:
        persist_activity_log(log)
    except OSError:
        pass  # logging must never break the actual response


class RoleRequest(BaseModel):
    role: str


class DecisionRequest(BaseModel):
    role: str
    username: str
    note: Optional[str] = None


class ExecuteRequest(BaseModel):
    role: str
    username: str
    idempotency_key: Optional[str] = None


@router.get("")
@router.get("/")
def action_center(role: str = "md"):
    from agent_core.action_center.service import UnauthorizedActionCenterError, get_action_center

    try:
        return get_action_center(_bi_result(), role=role)
    except UnauthorizedActionCenterError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/{action_id}/approve")
def approve(action_id: str, body: DecisionRequest):
    from agent_core.action_center.service import ActionNotFoundError, ReviewOnlyActionError, approve_action, find_intent
    from agent_core.approval.approval_engine import InvalidStateTransitionError, UnauthorizedApproverError
    from agent_core.approval.approval_rules import can_approve

    if not can_approve(body.role):
        raise HTTPException(status_code=403, detail=f"Role '{body.role}' is not permitted to approve actions")

    bi_result = _bi_result()
    try:
        intent = find_intent(bi_result, action_id)
    except ActionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        record = approve_action(intent, body.username, body.role, note=body.note)
    except ReviewOnlyActionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except UnauthorizedApproverError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    _log("approve", body.username, body.role, action_id, intent["action_type"], "PROPOSED", record["state"], body.note or intent["reason"])
    return record


@router.post("/{action_id}/reject")
def reject(action_id: str, body: DecisionRequest):
    from agent_core.action_center.service import ActionNotFoundError, ReviewOnlyActionError, find_intent, reject_action
    from agent_core.approval.approval_engine import InvalidStateTransitionError, UnauthorizedApproverError
    from agent_core.approval.approval_rules import can_approve

    if not can_approve(body.role):
        raise HTTPException(status_code=403, detail=f"Role '{body.role}' is not permitted to reject actions")

    bi_result = _bi_result()
    try:
        intent = find_intent(bi_result, action_id)
    except ActionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        record = reject_action(intent, body.username, body.role, note=body.note)
    except ReviewOnlyActionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except UnauthorizedApproverError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    _log("reject", body.username, body.role, action_id, intent["action_type"], "PENDING_APPROVAL", record["state"], body.note or intent["reason"])
    return record


@router.post("/{action_id}/execute")
def execute(action_id: str, body: ExecuteRequest):
    from agent_core.action_center.service import ActionNotFoundError, ReviewOnlyActionError, execute_action, find_intent
    from agent_core.approval.approval_rules import can_approve
    from agent_core.operations.rate_limiter import get_rate_limiter_registry

    if not can_approve(body.role):
        raise HTTPException(status_code=403, detail=f"Role '{body.role}' is not permitted to execute actions")

    limit_check = get_rate_limiter_registry().check("action_center_execution", body.username)
    if not limit_check.allowed:
        raise HTTPException(status_code=429, detail={"error": "rate limit exceeded for action_center_execution", **limit_check.to_dict()})

    bi_result = _bi_result()
    try:
        intent = find_intent(bi_result, action_id)
    except ActionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        record = execute_action(intent, role=body.role, idempotency_key=body.idempotency_key)
    except ReviewOnlyActionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    _log(
        "execute", body.username, body.role, action_id, intent["action_type"], "APPROVED",
        record["execution_status"], intent["reason"], error=record.get("error"),
    )

    if record["execution_status"] in ("forbidden", "not_approved", "action_not_available", "kill_switch_active"):
        raise HTTPException(status_code=400, detail=record)

    return record

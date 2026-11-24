"""Human Approval Engine + Safe Action Framework API — Phase 6 Part 11.

Role permission note: same pattern as `agent_core_test.py` — FastAPI has no
user-level auth of its own in this codebase; Express (`requireAuth` +
`requireRole`) is the real gate, and `role` is forwarded in the body as a
defense-in-depth re-check, exactly like every other router here. Per
`APPROVAL_ARCHITECTURE_AUDIT.md`, `md` is the only role authorized to
review/approve/reject/execute — every endpoint below re-checks that
server-side via `agent_core.approval.approval_rules.can_approve()` (approve/
reject/execute) or a direct `role == "md"` check (list/get, kept
consistent with the write endpoints rather than opened to other roles,
since there is no established need for desk roles to see pending
approvals).

Every mutating endpoint here goes through `ApprovalEngine`/
`SafeActionExecutor` — neither of which contains a write, messaging, or
Tally call anywhere in their own code (see their module docstrings) — and
every mutation is logged via the same `build_activity_log`/
`persist_activity_log` path every prior phase's endpoints already use
(Part 9).

Path note: the spec's example paths were `GET /agent-core/approvals` and
`GET /agent-core/approvals/{id}`. Both are implemented here as `POST` (`/list`,
`/{id}/get`) instead — the same deviation Phase 5 made and documented for
`/events/test`/`/workflow/test`, for the same reason: every route in this
FastAPI service (including reads) takes `role` in a JSON body because
FastAPI has no session/cookie of its own to read it from, and a `GET` body
is unconventional and stripped by some HTTP clients/proxies. Mounted at
`/agent-core` (not `/agent-core-test`) since this is real functionality, not
a test harness.
"""
from __future__ import annotations

from typing import Any, Optional

from core import config  # noqa: F401
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agent_core.approval.approval_engine import (
    ApprovalNotFoundError,
    InvalidStateTransitionError,
    MaterialChangeRequiresNewCandidateError,
    UnauthorizedApproverError,
    get_approval_engine,
)
from agent_core.approval.approval_models import ApprovalState
from agent_core.approval.approval_rules import can_approve
from agent_core.actions.safe_action_executor import get_safe_action_executor

router = APIRouter()


class ListApprovalsRequest(BaseModel):
    role: str
    state: Optional[str] = None


class ApprovalIdRequest(BaseModel):
    role: str


class DecisionRequest(BaseModel):
    role: str
    username: str
    # Multi-person accounts — the real person behind `username` (a
    # shared login like "md" can be several people); optional so an
    # older caller still validates.
    person_name: Optional[str] = None
    note: Optional[str] = None


class ExecuteRequest(BaseModel):
    role: str
    username: str
    action_type: str
    idempotency_key: Optional[str] = None


def _require_approver(role: str) -> None:
    if not can_approve(role):
        raise HTTPException(status_code=403, detail=f"Role '{role}' is not permitted to review approvals")


def _log(agent_name: str, trigger: str, context_summary: str, result_dict: dict[str, Any], status: str, risk: str, error: str | None = None) -> None:
    from agent_core.integrations.activity_logging import persist_activity_log
    from agent_core.logging.agent_activity_models import AgentActivityLog

    log = AgentActivityLog(
        agent_name=agent_name,
        trigger=trigger,
        action=f"{agent_name}.{trigger}()",
        result=result_dict.get("state") or result_dict.get("execution_status") or status,
        status=status,
        input_summary=context_summary,
        tools_used=[],
        decision_summary=result_dict.get("decision_reason") or result_dict.get("result_summary") or "",
        risk_level=risk,
        error=error,
    )
    try:
        persist_activity_log(log)
    except OSError:
        pass  # logging must never break the actual response


@router.post("/approvals/list")
def list_approvals(body: ListApprovalsRequest):
    if body.role != "md":
        raise HTTPException(status_code=403, detail=f"Role '{body.role}' is not permitted to view approvals")
    state_filter = None
    if body.state:
        try:
            state_filter = ApprovalState(body.state)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Unknown state: {body.state}")
    engine = get_approval_engine()
    records = engine.list(state=state_filter)
    return {"approvals": [r.to_dict() for r in records]}


@router.post("/approvals/{approval_id}/get")
def get_approval(approval_id: str, body: ApprovalIdRequest):
    if body.role != "md":
        raise HTTPException(status_code=403, detail=f"Role '{body.role}' is not permitted to view approvals")
    engine = get_approval_engine()
    try:
        record = engine.get(approval_id)
    except ApprovalNotFoundError:
        raise HTTPException(status_code=404, detail=f"No approval found for {approval_id}")
    return record.to_dict()


@router.post("/approvals/{approval_id}/approve")
def approve_approval(approval_id: str, body: DecisionRequest):
    _require_approver(body.role)
    engine = get_approval_engine()
    try:
        record = engine.approve(approval_id, body.username, body.role, note=body.note, person_name=body.person_name)
    except ApprovalNotFoundError:
        raise HTTPException(status_code=404, detail=f"No approval found for {approval_id}")
    except UnauthorizedApproverError:
        raise HTTPException(status_code=403, detail=f"Role '{body.role}' cannot approve")
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    result = record.to_dict()
    _log("approval_engine", "approve", f"approval_id={approval_id}", result, "success", record.context.risk_level.value)
    from agent_core.integrations.audit_log import record_decision

    record_decision(
        "approval_engine", approval_id, "approved", body.username, reason=body.note,
        extra={"person_name": body.person_name} if body.person_name else None,
    )
    return result


@router.post("/approvals/{approval_id}/reject")
def reject_approval(approval_id: str, body: DecisionRequest):
    _require_approver(body.role)
    engine = get_approval_engine()
    try:
        record = engine.reject(approval_id, body.username, body.role, note=body.note, person_name=body.person_name)
    except ApprovalNotFoundError:
        raise HTTPException(status_code=404, detail=f"No approval found for {approval_id}")
    except UnauthorizedApproverError:
        raise HTTPException(status_code=403, detail=f"Role '{body.role}' cannot reject")
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    result = record.to_dict()
    _log("approval_engine", "reject", f"approval_id={approval_id}", result, "success", record.context.risk_level.value)
    from agent_core.integrations.audit_log import record_decision

    record_decision(
        "approval_engine", approval_id, "rejected", body.username, reason=body.note,
        extra={"person_name": body.person_name} if body.person_name else None,
    )
    return result


@router.post("/approvals/{approval_id}/review")
def begin_review(approval_id: str, body: DecisionRequest):
    _require_approver(body.role)
    engine = get_approval_engine()
    try:
        record = engine.begin_review(approval_id, body.username, body.role, person_name=body.person_name)
    except ApprovalNotFoundError:
        raise HTTPException(status_code=404, detail=f"No approval found for {approval_id}")
    except UnauthorizedApproverError:
        raise HTTPException(status_code=403, detail=f"Role '{body.role}' cannot review")
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return record.to_dict()


@router.post("/approvals/{approval_id}/execute")
def execute_approval(approval_id: str, body: ExecuteRequest):
    _require_approver(body.role)
    from agent_core.operations.rate_limiter import get_rate_limiter_registry

    limit_check = get_rate_limiter_registry().check("approval_execution", body.username)
    if not limit_check.allowed:
        raise HTTPException(status_code=429, detail={"error": "rate limit exceeded for approval_execution", **limit_check.to_dict()})

    executor = get_safe_action_executor()
    action_record = executor.execute(
        approval_id=approval_id,
        action_type_value=body.action_type,
        executed_by_role=body.role,
        idempotency_key=body.idempotency_key,
    )
    result = action_record.to_dict()
    engine = get_approval_engine()
    try:
        approval = engine.get(approval_id)
        risk = approval.context.risk_level.value
    except ApprovalNotFoundError:
        risk = "low"
    _log(
        "safe_action_executor",
        "execute",
        f"approval_id={approval_id}, action_type={body.action_type}",
        result,
        result["execution_status"],
        risk,
        error=result.get("error"),
    )

    if action_record.execution_status.value in ("forbidden", "not_approved", "action_not_available"):
        # Fail safely with a clear 400, never a silent 200 for a blocked action.
        raise HTTPException(status_code=400, detail=result)

    return result


# ---------------------------------------------------------------------------
# Unified pending-actions list — MASTER TASK v4, Phase 7. Read-only
# aggregation over this ApprovalEngine plus every Phase 1-6 draft store;
# see services/unified_approvals_service.py's own module docstring for
# why approve stays a link to the originating page while reject is
# handled generically here.
# ---------------------------------------------------------------------------


class UnifiedRejectRequest(BaseModel):
    role: str
    username: str
    reason: Optional[str] = None


@router.post("/approvals/unified/list")
def list_unified_approvals(body: ListApprovalsRequest):
    from services.unified_approvals_service import list_unified_pending

    try:
        return list_unified_pending(body.role)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/approvals/unified/{source_type}/{item_id}/reject")
def reject_unified_approval(source_type: str, item_id: str, body: UnifiedRejectRequest):
    from services.unified_approvals_service import reject_unified_item

    try:
        return reject_unified_item(source_type, item_id, body.role, body.username, reason=body.reason)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=409 if "already decided" in str(exc) else 400, detail=str(exc))

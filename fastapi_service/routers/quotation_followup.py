"""Customer Follow-up & Quotation-to-Order API — Phase 58.

Thin router. All real logic lives in services.quotation_followup_service
(orchestration) and agent_core.quotation_followup.* (calculation and
persistence). Roles allowed: md/desk1/desk2 — the exact same real RBAC
gate `server/src/routes/quotation.routes.ts` already uses for the
quotation feature this extends; configuration changes are narrowed
further to md-only.
"""
from __future__ import annotations

from typing import Any

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()


def _map_permission_error(exc: PermissionError) -> HTTPException:
    return HTTPException(status_code=403, detail=str(exc))


@router.get("/dashboard")
def dashboard(role: str = "desk1") -> dict[str, Any]:
    from services.quotation_followup_service import get_dashboard

    try:
        return get_dashboard(role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


@router.get("/quotations/{quote_no:path}")
def quotation_detail(quote_no: str, role: str = "desk1") -> dict[str, Any]:
    from services.quotation_followup_service import get_quotation_detail

    try:
        return get_quotation_detail(quote_no, role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class SetStatusRequest(BaseModel):
    role: str
    username: str
    status: str
    notes: str = ""


@router.post("/quotations/{quote_no:path}/status")
def set_quotation_status(quote_no: str, body: SetStatusRequest) -> dict[str, Any]:
    from agent_core.quotation_followup.quotation_status_store import (
        InvalidQuotationStatusError,
        UnauthorizedFollowUpChangeError,
        get_quotation_status_store,
    )

    try:
        record = get_quotation_status_store().set_status(quote_no, body.status, body.username, body.role, body.notes)
    except UnauthorizedFollowUpChangeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except InvalidQuotationStatusError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return record.to_dict()


class ConvertRequest(BaseModel):
    role: str
    username: str
    order_reference: str
    notes: str = ""


@router.post("/quotations/{quote_no:path}/convert")
def convert_quotation(quote_no: str, body: ConvertRequest) -> dict[str, Any]:
    from agent_core.quotation_followup.conversion_service import (
        AlreadyConvertedError,
        ConversionNotAllowedError,
        QuotationNotFoundError,
        convert_quotation_to_order,
    )
    from agent_core.quotation_followup.quotation_status_store import UnauthorizedFollowUpChangeError

    try:
        return convert_quotation_to_order(quote_no, body.order_reference, body.username, body.role, body.notes)
    except UnauthorizedFollowUpChangeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except QuotationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AlreadyConvertedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (ConversionNotAllowedError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------


class CreateTaskRequest(BaseModel):
    role: str
    username: str
    quote_no: str | None = None
    customer_name: str
    customer_key: str | None = None
    assigned_to: str
    due_date: str
    priority: str = "MEDIUM"
    reason: str = ""
    notes: str = ""
    requires_external_contact: bool = False


@router.post("/tasks")
def create_task(body: CreateTaskRequest) -> dict[str, Any]:
    from agent_core.quotation_followup.followup_task_store import (
        InvalidTaskStateError,
        UnauthorizedTaskChangeError,
        get_followup_task_store,
    )

    try:
        task = get_followup_task_store().create_task(
            quote_no=body.quote_no, customer_name=body.customer_name, customer_key=body.customer_key,
            assigned_to=body.assigned_to, due_date=body.due_date, priority=body.priority,
            reason=body.reason, notes=body.notes, requires_external_contact=body.requires_external_contact,
            username=body.username, role=body.role,
        )
    except UnauthorizedTaskChangeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (InvalidTaskStateError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return task.to_dict()


@router.get("/tasks")
def list_tasks(role: str = "desk1") -> dict[str, Any]:
    if role not in ("md", "desk1", "desk2"):
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view follow-up tasks")
    from agent_core.quotation_followup.followup_task_store import get_followup_task_store

    return {"tasks": [t.to_dict() for t in get_followup_task_store().list_all()]}


class UpdateTaskRequest(BaseModel):
    role: str
    username: str
    status: str | None = None
    notes: str | None = None
    append_note: str | None = None
    next_follow_up_date: str | None = None
    assigned_to: str | None = None
    due_date: str | None = None
    priority: str | None = None


@router.post("/tasks/{task_id}")
def update_task(task_id: str, body: UpdateTaskRequest) -> dict[str, Any]:
    from agent_core.quotation_followup.followup_task_store import (
        InvalidTaskStateError,
        UnauthorizedTaskChangeError,
        get_followup_task_store,
    )

    try:
        task = get_followup_task_store().update_task(
            task_id, body.username, body.role, status=body.status, notes=body.notes,
            append_note=body.append_note, next_follow_up_date=body.next_follow_up_date,
            assigned_to=body.assigned_to, due_date=body.due_date, priority=body.priority,
        )
    except UnauthorizedTaskChangeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except InvalidTaskStateError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return task.to_dict()


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------


@router.get("/config")
def get_config(role: str = "md") -> dict[str, Any]:
    if role not in ("md", "desk1", "desk2"):
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view follow-up configuration")
    from agent_core.quotation_followup.followup_config_store import get_followup_config_store

    return get_followup_config_store().get().to_dict()


class UpdateConfigRequest(BaseModel):
    role: str
    username: str
    default_validity_days: int | None = None
    expiry_warning_days: int | None = None
    auto_task_days_after_send: int | None = None
    default_follow_up_interval_days: int | None = None
    auto_task_creation_enabled: bool | None = None


@router.post("/config")
def update_config(body: UpdateConfigRequest) -> dict[str, Any]:
    from agent_core.quotation_followup.followup_config_store import (
        UnauthorizedFollowUpConfigChangeError,
        get_followup_config_store,
    )

    changes = body.model_dump(exclude={"role", "username"}, exclude_none=True)
    try:
        cfg = get_followup_config_store().update(body.role, body.username, **changes)
    except UnauthorizedFollowUpConfigChangeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return cfg.to_dict()


# ---------------------------------------------------------------------------
# Sweep (scheduler + manual trigger)
# ---------------------------------------------------------------------------


class SweepRequest(BaseModel):
    role: str = "md"
    username: str = "scheduler"
    triggered_by: str = "manual"


@router.post("/sweep")
def sweep(body: SweepRequest) -> dict[str, Any]:
    from services.quotation_followup_service import sweep_now

    return sweep_now(body.role, body.username)


# MASTER TASK v3, Part 8 — Tender & Quotation Agent. GET is read-only
# (preview only); POST queues to the local TEST MODE outbox only — see
# quotation_followup_service.py's own docstrings for the structural
# guarantee that neither path can ever reach a real sender.
@router.get("/draft-followups")
def draft_followups(role: str = "desk1") -> dict[str, Any]:
    from services.quotation_followup_service import draft_followups as _draft

    try:
        return _draft(role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


@router.post("/queue-followup-drafts")
def queue_followup_drafts(role: str = "desk1") -> dict[str, Any]:
    from services.quotation_followup_service import queue_followup_drafts as _queue

    try:
        return _queue(role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc

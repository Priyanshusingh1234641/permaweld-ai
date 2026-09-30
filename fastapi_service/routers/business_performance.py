"""Business Performance Intelligence & Executive Decision Support API — Phase 60.

Thin router. All real logic lives in services.business_performance_service
(composition) and agent_core.business_performance.* (calculation).
md-only throughout — matches agent_core.business_intelligence.service and
agent_core.action_center.service's own existing gate.
"""
from __future__ import annotations

from typing import Any

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

router = APIRouter()


def _map_permission_error(exc: PermissionError) -> HTTPException:
    return HTTPException(status_code=403, detail=str(exc))


@router.get("/overview")
def overview(role: str = "md") -> dict[str, Any]:
    from services.business_performance_service import get_overview

    try:
        return get_overview(role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


@router.get("/period-comparison")
def period_comparison(role: str = "md") -> dict[str, Any]:
    from agent_core.business_performance.period_comparison import (
        UnauthorizedPeriodComparisonError,
        compute_sales_period_comparison,
    )

    try:
        return compute_sales_period_comparison(role)
    except UnauthorizedPeriodComparisonError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/driver-analysis")
def driver_analysis(role: str = "md") -> dict[str, Any]:
    from agent_core.business_performance.driver_analysis import compute_sales_drivers

    result = compute_sales_drivers(role)
    if result.get("status") == "UNAUTHORIZED":
        raise HTTPException(status_code=403, detail=result.get("reason"))
    return result


@router.get("/report")
def report(role: str = "md") -> Response:
    from services.business_performance_service import get_report_pdf

    try:
        pdf_bytes = get_report_pdf(role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="executive_business_summary.pdf"'},
    )


# ---------------------------------------------------------------------------
# Tasks — convert a supported insight into an internal follow-up task,
# reusing agent_core.quotation_followup.followup_task_store (Phase 58/59
# infrastructure), never a new follow-up system.
# ---------------------------------------------------------------------------


class CreateTaskRequest(BaseModel):
    role: str
    username: str
    subject: str
    related_reference: str | None = None
    related_amount: float | None = None
    assigned_to: str
    due_date: str
    priority: str = "MEDIUM"
    reason: str = ""
    notes: str = ""


@router.post("/tasks")
def create_task(body: CreateTaskRequest) -> dict[str, Any]:
    from agent_core.quotation_followup.followup_task_store import InvalidTaskStateError, UnauthorizedTaskChangeError
    from services.business_performance_service import create_performance_task

    try:
        return create_performance_task(
            role=body.role, username=body.username, subject=body.subject,
            related_reference=body.related_reference, related_amount=body.related_amount,
            assigned_to=body.assigned_to, due_date=body.due_date, priority=body.priority,
            reason=body.reason, notes=body.notes,
        )
    except UnauthorizedTaskChangeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (InvalidTaskStateError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/tasks")
def list_tasks(role: str = "md") -> dict[str, Any]:
    from services.business_performance_service import list_performance_tasks

    try:
        return list_performance_tasks(role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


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
    from agent_core.quotation_followup.followup_task_store import InvalidTaskStateError, UnauthorizedTaskChangeError
    from services.business_performance_service import update_performance_task

    try:
        return update_performance_task(
            task_id, body.role, body.username, status=body.status, notes=body.notes,
            append_note=body.append_note, next_follow_up_date=body.next_follow_up_date,
            assigned_to=body.assigned_to, due_date=body.due_date, priority=body.priority,
        )
    except UnauthorizedTaskChangeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except InvalidTaskStateError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

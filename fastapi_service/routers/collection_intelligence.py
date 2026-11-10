"""Payment Collection Intelligence & Cash Flow Monitoring API — Phase 59.

Thin router. All real logic lives in services.collection_intelligence_service
(orchestration) and agent_core.collection_intelligence.* /
agent_core.quotation_followup.followup_task_store (calculation and
persistence, the latter reused from Phase 58). Roles allowed: md/desk3 —
the exact same real RBAC gate the existing Outstanding page and
agent_core/outstanding_intelligence use (ACCOUNTS_ROLES); configuration
and the manual sweep trigger are narrowed further to md-only.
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
def dashboard(role: str = "desk3") -> dict[str, Any]:
    from services.collection_intelligence_service import get_dashboard

    try:
        return get_dashboard(role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


@router.get("/receipts/{client_name:path}")
def receipts(client_name: str, role: str = "desk3") -> dict[str, Any]:
    from services.collection_intelligence_service import get_customer_receipts

    try:
        return get_customer_receipts(client_name, role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------


class CreateTaskRequest(BaseModel):
    role: str
    username: str
    customer_name: str
    customer_key: str | None = None
    assigned_to: str
    due_date: str
    priority: str = "MEDIUM"
    reason: str = ""
    notes: str = ""
    related_reference: str | None = None
    related_amount: float | None = None


@router.post("/tasks")
def create_task(body: CreateTaskRequest) -> dict[str, Any]:
    from agent_core.quotation_followup.followup_task_store import InvalidTaskStateError, UnauthorizedTaskChangeError
    from services.collection_intelligence_service import create_collection_task

    try:
        return create_collection_task(
            role=body.role, username=body.username, customer_name=body.customer_name,
            customer_key=body.customer_key, assigned_to=body.assigned_to, due_date=body.due_date,
            priority=body.priority, reason=body.reason, notes=body.notes,
            related_reference=body.related_reference, related_amount=body.related_amount,
        )
    except UnauthorizedTaskChangeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (InvalidTaskStateError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/tasks")
def list_tasks(role: str = "desk3") -> dict[str, Any]:
    from services.collection_intelligence_service import list_collection_tasks

    try:
        return list_collection_tasks(role)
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
    from services.collection_intelligence_service import update_collection_task

    try:
        return update_collection_task(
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


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------


@router.get("/config")
def get_config(role: str = "md") -> dict[str, Any]:
    if role not in ("md", "desk3"):
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view collection configuration")
    from agent_core.collection_intelligence.collection_config_store import get_collection_config_store

    return get_collection_config_store().get().to_dict()


class UpdateConfigRequest(BaseModel):
    role: str
    username: str
    auto_task_creation_enabled: bool | None = None
    auto_task_min_risk: str | None = None
    default_task_due_in_days: int | None = None


@router.post("/config")
def update_config(body: UpdateConfigRequest) -> dict[str, Any]:
    from agent_core.collection_intelligence.collection_config_store import (
        UnauthorizedCollectionConfigChangeError,
        get_collection_config_store,
    )

    changes = body.model_dump(exclude={"role", "username"}, exclude_none=True)
    try:
        cfg = get_collection_config_store().update(body.role, body.username, **changes)
    except UnauthorizedCollectionConfigChangeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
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
    from services.collection_intelligence_service import sweep_now

    return sweep_now(body.role, body.username)


# MASTER TASK v3, Part 8 — Collections Agent. GET is read-only (preview
# only); POST queues to the local TEST MODE outbox only — see
# collection_intelligence_service.py's own docstrings for the structural
# guarantee that neither path can ever reach a real sender.
@router.get("/draft-followups")
def draft_followups(role: str = "desk3") -> dict[str, Any]:
    from services.collection_intelligence_service import draft_followups as _draft

    try:
        return _draft(role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


@router.post("/queue-followup-drafts")
def queue_followup_drafts(role: str = "desk3") -> dict[str, Any]:
    from services.collection_intelligence_service import queue_followup_drafts as _queue

    try:
        return _queue(role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


# ---------------------------------------------------------------------------
# Payment Chaser — MASTER TASK v4, Phase 2
# ---------------------------------------------------------------------------


class GenerateChaserDraftsRequest(BaseModel):
    role: str
    username: str
    min_risk: str = "HIGH"
    cooldown_days: int | None = None


@router.post("/payment-chaser/generate")
def generate_chaser_drafts(body: GenerateChaserDraftsRequest) -> dict[str, Any]:
    from services.payment_chaser_service import generate_drafts

    try:
        return generate_drafts(body.role, body.username, body.min_risk, body.cooldown_days)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


@router.get("/payment-chaser/drafts")
def list_chaser_drafts(role: str = "desk3", status: str | None = None) -> dict[str, Any]:
    from services.payment_chaser_service import list_drafts

    try:
        return list_drafts(role, status)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


@router.get("/payment-chaser/drafts/{draft_id}")
def get_chaser_draft(draft_id: str, role: str = "desk3") -> dict[str, Any]:
    from services.payment_chaser_service import get_draft

    try:
        return get_draft(draft_id, role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class ApproveChaserDraftRequest(BaseModel):
    role: str
    username: str
    channel: str
    language: str


@router.post("/payment-chaser/drafts/{draft_id}/approve")
def approve_chaser_draft(draft_id: str, body: ApproveChaserDraftRequest) -> dict[str, Any]:
    from services.payment_chaser_service import approve_draft

    try:
        return approve_draft(draft_id, body.role, body.username, body.channel, body.language)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


class RejectChaserDraftRequest(BaseModel):
    role: str
    username: str
    reason: str | None = None


@router.post("/payment-chaser/drafts/{draft_id}/reject")
def reject_chaser_draft(draft_id: str, body: RejectChaserDraftRequest) -> dict[str, Any]:
    from services.payment_chaser_service import reject_draft

    try:
        return reject_draft(draft_id, body.role, body.username, reason=body.reason)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


class SetDisputeFlagRequest(BaseModel):
    role: str
    username: str
    client_name: str
    flagged: bool
    reason: str = ""


@router.post("/payment-chaser/dispute-flag")
def set_dispute_flag(body: SetDisputeFlagRequest) -> dict[str, Any]:
    from services.payment_chaser_service import set_dispute_flag as _set

    try:
        return _set(body.role, body.username, body.client_name, body.flagged, body.reason)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/payment-chaser/dispute-flags")
def list_dispute_flags(role: str = "desk3") -> dict[str, Any]:
    from services.payment_chaser_service import list_dispute_flags

    try:
        return list_dispute_flags(role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc

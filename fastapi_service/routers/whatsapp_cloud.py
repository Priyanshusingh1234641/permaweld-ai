"""WhatsApp Cloud API — MASTER TASK v4, Phase 6.

The two webhook endpoints have NO role gate — Meta cannot present a
JWT. Their real security boundary is signature/token verification,
done in Express BEFORE the request ever reaches this router (Express
captures the raw request bytes needed for the HMAC check and forwards
only an already-verified payload here) — see
server/src/routes/whatsappCloud.routes.ts. Every other endpoint is
md-only.
"""
from __future__ import annotations

from typing import Any

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

router = APIRouter()


def _map_permission_error(exc: PermissionError) -> HTTPException:
    return HTTPException(status_code=403, detail=str(exc))


@router.get("/webhook/verify")
def verify_webhook(mode: str | None = None, token: str | None = None, challenge: str | None = None) -> Response:
    from services.whatsapp_cloud_service import verify_webhook_subscription

    try:
        verify_webhook_subscription(mode, token)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return Response(content=challenge or "", media_type="text/plain")


@router.post("/webhook")
def receive_webhook(payload: dict[str, Any]) -> dict[str, Any]:
    from services.whatsapp_cloud_service import handle_webhook

    return handle_webhook(payload)


@router.get("/status")
def status(role: str = "desk1") -> dict[str, Any]:
    from services.whatsapp_cloud_service import get_status

    try:
        return get_status(role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


@router.get("/inbound")
def inbound_messages(role: str = "desk1") -> dict[str, Any]:
    from services.whatsapp_cloud_service import list_inbound_messages

    try:
        return list_inbound_messages(role)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


class QueueOutboundRequest(BaseModel):
    role: str
    username: str
    template_name: str
    to_number: str
    params: dict[str, Any] = {}


@router.post("/outbound/queue")
def queue_outbound(body: QueueOutboundRequest) -> dict[str, Any]:
    from services.whatsapp_cloud_service import queue_outbound_draft

    try:
        return queue_outbound_draft(body.role, body.username, body.template_name, body.to_number, body.params)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/outbound/drafts")
def list_outbound(role: str = "desk1", status: str | None = None) -> dict[str, Any]:
    from services.whatsapp_cloud_service import list_outbound_drafts

    try:
        return list_outbound_drafts(role, status)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc


class DecideOutboundRequest(BaseModel):
    role: str
    username: str
    reason: str | None = None


@router.post("/outbound/drafts/{draft_id}/approve")
def approve_outbound(draft_id: str, body: DecideOutboundRequest) -> dict[str, Any]:
    from services.whatsapp_cloud_service import approve_outbound_draft

    try:
        return approve_outbound_draft(draft_id, body.role, body.username)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/outbound/drafts/{draft_id}/reject")
def reject_outbound(draft_id: str, body: DecideOutboundRequest) -> dict[str, Any]:
    from services.whatsapp_cloud_service import reject_outbound_draft

    try:
        return reject_outbound_draft(draft_id, body.role, body.username, reason=body.reason)
    except PermissionError as exc:
        raise _map_permission_error(exc) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

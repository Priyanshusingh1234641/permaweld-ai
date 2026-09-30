"""Alert Acknowledgement API — Smart Features Phase 8 Part 3.

Thin HTTP layer only — all real logic lives in
agent_core.alerts.acknowledgement_service (framework-agnostic,
independently testable), matching this codebase's existing convention
(outstanding_intelligence.py, daily_snapshot.py, etc.).

Role permission note: same pattern as agent_core_approvals.py — Express is
the real gate (requireAuth); `role` and `username` are forwarded from the
verified JWT in the body as a defense-in-depth re-check. Acknowledging (or
listing) an alert requires the SAME role authorization the alert's own
category already requires to be SEEN (Part 3: "Other roles may acknowledge
ONLY alerts they are already authorized to see") — reusing
ALERT_CATEGORY_ROLES via acknowledgement_service, never a new permission.

This is explicitly NOT routed through the Approval Engine or Safe Action
Framework (Part 10: "Alert acknowledgement is NOT business execution") —
neither is imported or called anywhere in this file or in
acknowledgement_service.py.

POST (not GET) for both routes, including the list — the same deviation
agent_core_approvals.py already made and documented: FastAPI has no
session of its own to read a role/username from, so every route here takes
them in a JSON body.
"""
from __future__ import annotations

from core import config  # noqa: F401
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agent_core.alerts.acknowledgement_service import (
    UnauthorizedAcknowledgementError,
    UnknownRoleError,
    acknowledge_alert,
    list_acknowledgements_for_role,
)

router = APIRouter()


class AcknowledgeRequest(BaseModel):
    alert_id: str
    category: str
    explanation: str
    role: str
    username: str


class ListAcknowledgementsRequest(BaseModel):
    role: str


@router.post("/acknowledge")
def acknowledge(body: AcknowledgeRequest):
    try:
        record = acknowledge_alert(body.alert_id, body.category, body.explanation, body.role, body.username)
    except UnknownRoleError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except UnauthorizedAcknowledgementError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    return record.to_dict()


@router.post("/list")
def list_acknowledgements(body: ListAcknowledgementsRequest):
    try:
        records = list_acknowledgements_for_role(body.role)
    except UnknownRoleError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    return {"acknowledgements": [r.to_dict() for r in records]}

"""GeM Chrome Extension backend — MASTER TASK v4, Phase 5.

Thin router. GET /keywords is intentionally public/unauthenticated —
content.js (a content script with no simple login session) fetches it
at scan time; a keyword string carries no business-sensitive data.
Every write (keyword add/remove/confirm, lead capture) requires a role,
checked here and re-checked at the Express layer.
"""
from __future__ import annotations

from typing import Any

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()

ALLOWED_LEAD_ROLES = frozenset({"md", "desk2"})


def _require_md(role: str, action: str) -> None:
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to {action} (md only)")


def _require_lead_role(role: str, action: str) -> None:
    if role not in ALLOWED_LEAD_ROLES:
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to {action}")


@router.get("/keywords")
def list_keywords() -> dict[str, Any]:
    from agent_core.gem_tender_extension.keyword_store import get_gem_keyword_store

    return {"keywords": get_gem_keyword_store().list_all()}


class AddKeywordRequest(BaseModel):
    role: str
    username: str
    keyword: str


@router.post("/keywords")
def add_keyword(body: AddKeywordRequest) -> dict[str, Any]:
    _require_md(body.role, "edit the GeM keyword list")
    from agent_core.gem_tender_extension.keyword_store import get_gem_keyword_store

    try:
        return get_gem_keyword_store().add(body.keyword, body.username).to_dict()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/keywords/{keyword}")
def remove_keyword(keyword: str, role: str = "desk1") -> dict[str, Any]:
    _require_md(role, "edit the GeM keyword list")
    from agent_core.gem_tender_extension.keyword_store import get_gem_keyword_store

    removed = get_gem_keyword_store().remove(keyword)
    if not removed:
        raise HTTPException(status_code=404, detail=f"no keyword {keyword!r}")
    return {"status": "ok"}


class ConfirmKeywordRequest(BaseModel):
    role: str
    confirmed: bool = True


@router.post("/keywords/{keyword}/confirm")
def confirm_keyword(keyword: str, body: ConfirmKeywordRequest) -> dict[str, Any]:
    _require_md(body.role, "confirm a GeM keyword")
    from agent_core.gem_tender_extension.keyword_store import get_gem_keyword_store

    try:
        return get_gem_keyword_store().confirm(keyword, body.confirmed).to_dict()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class AddLeadRequest(BaseModel):
    role: str
    username: str
    offer_no: str
    client_name: str
    items_summary: str = ""
    link: str | None = None
    category: str | None = None
    validity: str | None = None


@router.post("/leads")
def add_lead(body: AddLeadRequest) -> dict[str, Any]:
    _require_lead_role(body.role, "capture a GeM tender lead")
    from agent_core.gem_tender_extension.tender_lead_store import get_gem_tender_lead_store

    return get_gem_tender_lead_store().add_lead(
        body.offer_no, body.client_name, body.items_summary, body.link, body.category, body.validity, captured_by=body.username,
    )


@router.get("/leads")
def list_leads(role: str = "desk2") -> dict[str, Any]:
    _require_lead_role(role, "view GeM tender leads")
    from agent_core.gem_tender_extension.tender_lead_store import get_gem_tender_lead_store

    return {"leads": get_gem_tender_lead_store().list_all()}


class MarkLeadReviewedRequest(BaseModel):
    role: str


@router.post("/leads/{lead_id}/mark-reviewed")
def mark_lead_reviewed(lead_id: str, body: MarkLeadReviewedRequest) -> dict[str, Any]:
    _require_lead_role(body.role, "update a GeM tender lead")
    from agent_core.gem_tender_extension.tender_lead_store import get_gem_tender_lead_store

    try:
        return get_gem_tender_lead_store().mark_reviewed(lead_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

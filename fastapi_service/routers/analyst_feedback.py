"""Data Analyst AI feedback API — MASTER TASK v3, Part 3.

Thin HTTP layer only — all real logic lives in agent_core.analytics_
store.feedback (framework-agnostic, independently testable), same
convention as data_accuracy.py. MD-only, same gate as query_metric
itself (agent_core/llm/tools.py's own TOOL_ROLE_REQUIREMENTS).
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()


def _require_md(role: str) -> None:
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role '{role}' is not permitted to access Data Analyst AI feedback (md only)")


class FeedbackRequest(BaseModel):
    role: str
    username: str
    # Multi-person accounts — the real person who submitted this (a
    # shared login like "md" can be several people); optional so an
    # older caller/stored record without it still validates.
    person_name: Optional[str] = None
    question: str
    rating: str
    tool_name: Optional[str] = None
    tool_args: Optional[dict[str, Any]] = None
    comment: Optional[str] = None


@router.post("")
@router.post("/")
def submit_feedback(body: FeedbackRequest):
    _require_md(body.role)
    from agent_core.analytics_store.feedback import record_feedback

    if body.rating not in ("up", "down"):
        raise HTTPException(status_code=400, detail="rating must be 'up' or 'down'")

    return record_feedback(
        question=body.question,
        rating=body.rating,
        username=body.username,
        person_name=body.person_name,
        tool_name=body.tool_name,
        tool_args=body.tool_args,
        comment=body.comment,
    )


@router.get("")
@router.get("/")
def list_feedback_endpoint(role: str, limit: int = 50):
    _require_md(role)
    from agent_core.analytics_store.feedback import list_feedback

    return {"feedback": list_feedback(limit=limit)}

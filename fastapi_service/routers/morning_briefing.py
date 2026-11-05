"""MD Morning Briefing API — MASTER TASK v3, Part 6.

Thin HTTP layer only — real logic lives in fastapi_service.services.
morning_briefing_service (framework-agnostic, independently testable),
matching this codebase's established data_accuracy.py/smart_stock.py
convention. Read/compute-and-cache only — this endpoint never sends
anything anywhere.
"""
from __future__ import annotations

from core import config  # noqa: F401
from fastapi import APIRouter, HTTPException

router = APIRouter()


@router.get("/today")
def today(role: str):
    from services.morning_briefing_service import get_or_generate_morning_briefing

    try:
        return get_or_generate_morning_briefing(role)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e

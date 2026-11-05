"""Daily Business Report digest API — MASTER TASK v3, Part 6.

Thin HTTP layer only — real logic lives in services.
business_report_digest_service. /preview is read-only. /queue-test-send
only ever queues a TEST MODE outbox record — no real send exists behind
this router at all.
"""
from __future__ import annotations

from core import config  # noqa: F401
from fastapi import APIRouter, HTTPException

router = APIRouter()


@router.get("/preview")
def preview(role: str):
    from services.business_report_digest_service import build_todays_digest

    try:
        return build_todays_digest(role)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e


@router.post("/queue-test-send")
def queue_test_send(role: str):
    from services.business_report_digest_service import queue_test_send as _queue

    try:
        return _queue(role)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e

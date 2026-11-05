"""TEST MODE outbox viewer API — MASTER TASK v3, Parts 4/6/8.

Thin, READ-ONLY HTTP layer over agent_core.notifications.test_mode_outbox
— lets the owner see exactly what every TEST-MODE-only feature built in
this session's work (stock alerts, the daily business report, and later
Part 8's collections/tender drafts) would have sent, without any of it
ever being sent for real. md-only, since every queued record may contain
real business figures.
"""
from __future__ import annotations

from core import config  # noqa: F401
from fastapi import APIRouter, HTTPException

router = APIRouter()


def _require_md(role: str) -> None:
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role '{role}' is not permitted to view the TEST MODE outbox (md only)")


@router.get("/list")
def list_records(role: str, channel: str | None = None, limit: int = 50):
    _require_md(role)
    from agent_core.notifications.test_mode_outbox import list_outbox

    if channel is not None and channel not in ("email", "whatsapp", "sms"):
        raise HTTPException(status_code=400, detail=f"channel must be one of ('email', 'whatsapp', 'sms'), got {channel!r}")
    return {"status": "OK", "records": list_outbox(channel=channel, limit=limit)}  # type: ignore[arg-type]

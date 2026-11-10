"""Append-only, hash-chained audit log — viewer API, MASTER TASK v4,
Phase 7. md-only — this is a compliance/trust surface, not a general
activity feed (the pre-existing, truncated `agent_activity_log.json`
stays the general one)."""
from __future__ import annotations

from typing import Any

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from fastapi import APIRouter, HTTPException

router = APIRouter()


def _require_md(role: str) -> None:
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view the audit log (md only)")


@router.get("/entries")
def list_entries(role: str = "desk1", limit: int = 100, offset: int = 0) -> dict[str, Any]:
    _require_md(role)
    from agent_core.integrations.audit_log import get_audit_log

    log = get_audit_log()
    all_entries = log.list_all()
    page = all_entries[offset:] if offset else all_entries
    if limit is not None:
        page = page[:limit]
    return {"entries": page, "total_entries": len(all_entries)}


@router.get("/verify")
def verify_chain(role: str = "desk1") -> dict[str, Any]:
    _require_md(role)
    from agent_core.integrations.audit_log import get_audit_log

    return get_audit_log().verify_chain()

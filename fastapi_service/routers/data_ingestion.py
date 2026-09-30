"""Continuous Business Data Ingestion & Freshness — Phase 55.

Thin router. All real logic lives in services.data_ingestion (orchestration)
and agent_core.data_ingestion.freshness (status store) — see those modules'
own docstrings. md-only, matching every other operational/internal-metadata
endpoint in this service (live-sync, quality, learning dataset readiness):
this surface exposes source file paths and record counts, not raw business
figures, but is still internal operational detail, not for general roles
(Section 11).
"""
from __future__ import annotations

from typing import Any

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()


def _require_md(role: str) -> None:
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view data ingestion status")


@router.get("/status")
def data_ingestion_status(role: str = "md") -> dict[str, Any]:
    _require_md(role)
    from services.data_ingestion import check_status_all

    return {"sources": check_status_all()}


class RefreshRequest(BaseModel):
    role: str = "md"
    username: str | None = None
    # Omitted/None refreshes every registered source.
    source_id: str | None = None


@router.post("/refresh")
def data_ingestion_refresh(body: RefreshRequest) -> dict[str, Any]:
    if body.role != "md":
        raise HTTPException(status_code=403, detail=f"role {body.role!r} is not authorized to trigger a data refresh")
    from services.data_ingestion import SOURCE_REGISTRY, refresh_all, refresh_source

    if body.source_id is None:
        return refresh_all()
    if body.source_id not in SOURCE_REGISTRY:
        raise HTTPException(status_code=404, detail=f"Unknown data source: {body.source_id!r}")
    return refresh_source(body.source_id)

"""Daily Snapshot & Historical Comparison API — Smart Features Phase 2.

Thin HTTP layer only — all real logic lives in agent_core.snapshots (framework-
agnostic, importable and testable without FastAPI). md-only, matching
INTELLIGENCE_ROLES (next-app/lib/domain/roles.ts) and this codebase's
existing convention of re-checking role server-side in FastAPI as
defense-in-depth even though Express already gates it
(server/src/routes/dailySnapshot.routes.ts) — the same pattern
agent_core_test.py already uses.

READ ONLY with respect to business data. /capture's only write is an
upsert into agent_core's own isolated daily_snapshots.json file (see
agent_core/snapshots/daily_snapshot_store.py) — it never sends a message,
modifies an invoice/balance/Tally record, or executes a payment (see
SMART_FEATURES_IMPLEMENTATION_PLAN.md's Automation Safety rule, restated
for Phase 2 in SMART_PHASE2_IMPLEMENTATION_REPORT.md).
"""
from __future__ import annotations

from core import config  # noqa: F401
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()


def _require_md(role: str) -> None:
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role '{role}' is not permitted to access Daily Snapshot data (md only)")


class CaptureRequest(BaseModel):
    role: str
    snapshot_date: str | None = None
    triggered_by: str = "manual"


@router.post("/capture")
def capture(body: CaptureRequest):
    _require_md(body.role)
    from agent_core.snapshots.snapshot_capture import capture_daily_snapshot, UnauthorizedSnapshotCaptureError

    try:
        return capture_daily_snapshot(role=body.role, snapshot_date=body.snapshot_date, triggered_by=body.triggered_by)
    except UnauthorizedSnapshotCaptureError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.get("/list")
def list_snapshots(role: str):
    _require_md(role)
    from agent_core.snapshots.daily_snapshot_store import get_snapshot_store

    snapshots = get_snapshot_store().list_sorted()
    return {"count": len(snapshots), "snapshots": snapshots}


@router.get("/comparison")
def comparison(role: str):
    _require_md(role)
    from agent_core.snapshots.snapshot_comparison import build_daily_comparison

    return build_daily_comparison()

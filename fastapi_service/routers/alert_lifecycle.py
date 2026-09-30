"""Alert Lifecycle API — Smart Features Phase 9.

Thin HTTP layer only — all real logic lives in
agent_core.alerts.alert_lifecycle_service / alert_lifecycle_store /
alert_observation (framework-agnostic, independently testable), matching
this codebase's existing convention.

Two routes:

- `POST /observe` — triggered ONLY by the scheduled Alert Observation job
  (server/src/services/alertObservationScheduler.ts). No Express route is
  ever mounted for this path, so no browser client can reach it. Still
  requires `role == "md"` as defense-in-depth, the same internal-caller
  convention `snapshotScheduler.ts` already uses for the Daily Snapshot job.

- `POST /list` — role-gated per category exactly like the Smart Alert
  Center's own categories (`ALERT_CATEGORY_ROLES`) — a desk role only ever
  receives lifecycle records for the categories it is already authorized
  to see for the live alert itself.
"""
from __future__ import annotations

from core import config  # noqa: F401
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agent_core.alerts.acknowledgement_service import UnknownRoleError
from agent_core.alerts.alert_lifecycle_service import list_lifecycle_for_role, run_observation

router = APIRouter()


class ObserveRequest(BaseModel):
    role: str


class ListLifecycleRequest(BaseModel):
    role: str


@router.post("/observe")
def observe(body: ObserveRequest):
    if body.role != "md":
        raise HTTPException(status_code=403, detail="Only the internal scheduler (role=md) may trigger an observation")
    return run_observation()


@router.post("/list")
def list_lifecycle(body: ListLifecycleRequest):
    try:
        return list_lifecycle_for_role(body.role)
    except UnknownRoleError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

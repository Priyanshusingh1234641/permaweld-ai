"""Data Accuracy API — MASTER TASK v3, Part 2.

Thin HTTP layer only — all real logic lives in agent_core.data_accuracy
(framework-agnostic, independently testable), matching this codebase's
existing stock_intelligence.py/outstanding_intelligence.py convention.

READ ONLY — no endpoint here can modify anything in the app or in Tally.
MD-only: data accuracy across sales/outstanding/stock is an MD-level
concern, same gate as the "sales" and "automation" alert categories.
"""
from __future__ import annotations

from core import config  # noqa: F401
from fastapi import APIRouter, HTTPException

router = APIRouter()


def _require_md(role: str) -> None:
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role '{role}' is not permitted to access Data Accuracy (md only)")


@router.get("/report")
def report(role: str):
    _require_md(role)
    from agent_core.data_accuracy.service import run_data_accuracy_check

    result = run_data_accuracy_check()
    return {
        "status": result.status.value,
        "risk_level": result.risk_level.value,
        "summary": result.summary,
        "findings": result.findings,
        "errors": result.errors,
        **result.data,
    }


@router.post("/rebuild")
def rebuild(role: str):
    """Triggers an on-demand analytics-store rebuild (the same rebuild a
    scheduled job also runs) — useful right after a historical Tally sync
    so the Data Accuracy report reflects the latest data without waiting
    for the next scheduled rebuild. Rebuild-only, never a Tally write."""
    _require_md(role)
    from agent_core.analytics_store.build import rebuild_analytics_store

    return rebuild_analytics_store()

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
    """Fix 2 (F2, 2026-11-12) — serves the last computed report from a
    small cache file (near-instant), rather than re-running the full
    live Tally-comparison fan-out on every page load (previously
    11-25s+, sometimes unresponsive). `checked_at` inside the response
    is already the real time that cached result was computed — see
    agent_core.data_accuracy.service.get_report()."""
    _require_md(role)
    from agent_core.data_accuracy.service import get_report

    return get_report()


@router.post("/refresh")
def refresh(role: str):
    """Fix 2 (F2) — runs the real (slow) live Tally-comparison check and
    updates the cache GET /report serves. Called by the existing
    dataIngestion scheduler's 30-minute cycle
    (server/src/services/dataIngestionScheduler.ts) to keep the cache
    warm in the background, without any new scheduler/cron infra."""
    _require_md(role)
    from agent_core.data_accuracy.service import refresh_report_cache

    return refresh_report_cache()


@router.post("/rebuild")
def rebuild(role: str):
    """Triggers an on-demand analytics-store rebuild (the same rebuild a
    scheduled job also runs) — useful right after a historical Tally sync
    so the Data Accuracy report reflects the latest data without waiting
    for the next scheduled rebuild. Rebuild-only, never a Tally write.
    Fix 2 (F2) — also refreshes the Data Accuracy report cache
    afterward, so the "Rebuild from latest Tally data" button gives a
    genuinely fresh comparison, not the previous cached one. The report
    refresh is best-effort relative to the rebuild itself: a successful
    analytics-store rebuild is reported as success even if the
    (separately slow, Tally-dependent) report refresh that follows it
    fails — the next scheduled background refresh or page load's own
    stale-cache fallback picks it up instead of losing the real, already-
    completed rebuild behind an unrelated failure."""
    _require_md(role)
    from agent_core.analytics_store.build import rebuild_analytics_store
    from agent_core.data_accuracy.service import refresh_report_cache

    result = rebuild_analytics_store()
    try:
        refresh_report_cache()
    except Exception as exc:  # noqa: BLE001 — see docstring: best-effort, never masks the rebuild's own result
        import logging

        logging.getLogger(__name__).warning("Data Accuracy report refresh after rebuild failed: %s", exc)
    return result

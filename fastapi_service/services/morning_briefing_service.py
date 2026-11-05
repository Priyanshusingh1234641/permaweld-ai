"""MD Morning Briefing orchestration — MASTER TASK v3, Part 6.

Lives in fastapi_service (not agent_core), same layering reason
daily_report_service.py does — it composes a fastapi_service-layer
endpoint function (routers.agent_core_test.daily_summary(), the exact
same composition /daily-summary, Command Center, and the JARVIS
`get_daily_briefing` tool already use) and a small cache store. No
second briefing-computation engine: if daily_summary()'s own
composition ever changes, this changes with it automatically.

Idempotent per IST calendar date (today_ist(), reused from
report_store.py — not re-implemented): the first call on a given day
computes and caches; every later call that same day returns the exact
same cached result, so the 8:30 AM scheduled trigger and a later
on-demand fetch from the dashboard never disagree or double-compute.

Nothing here sends anything anywhere — this is a read/compute-and-cache
path only. Voice playback is entirely a frontend decision (the existing
useSpeechSynthesis() hook's own Sarvam/browser-fallback logic), and
"browser fallback" in the literal written sense is satisfied by this
endpoint always returning the full text regardless of whether any voice
engine is available at all.
"""
from __future__ import annotations

from typing import Any


def _require_md(role: str, action: str) -> None:
    if role != "md":
        raise PermissionError(f"role {role!r} is not authorized to {action} (md only)")


def get_or_generate_morning_briefing(role: str) -> dict[str, Any]:
    _require_md(role, "view the morning briefing")

    from agent_core.daily_reporting.morning_briefing import build_spoken_morning_briefing
    from agent_core.daily_reporting.morning_briefing_store import get_morning_briefing_store
    from agent_core.daily_reporting.report_store import today_ist

    date_str = today_ist().isoformat()
    store = get_morning_briefing_store()
    cached = store.get(date_str)
    if cached is not None:
        return {"status": "OK", "date": date_str, **cached}

    from routers.agent_core_test import DailySummaryRequest, daily_summary

    summary = daily_summary(DailySummaryRequest(role="md"))
    briefing = summary["briefing"]
    spoken_text = build_spoken_morning_briefing(briefing)

    record = {"spoken_text": spoken_text, "sections": briefing.get("sections", {}), "generated_at": summary["generated_at"]}
    store.upsert(date_str, record)
    return {"status": "OK", "date": date_str, **record}

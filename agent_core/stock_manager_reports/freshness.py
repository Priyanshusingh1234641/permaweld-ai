"""Freshness badge for the latest stock manager report — STEP 2's own
thresholds: amber past 24 hours, red past 7 days. "If no report for
today, keep last one with badge — never silently fall back to stale
data" is satisfied by construction: the caller always passes whatever
the LATEST real report actually is (store.get_latest_report()); this
module only classifies how stale it is, never substitutes a different
report or hides the real date.
"""
from __future__ import annotations

from datetime import date as _date, datetime, time, timezone
from typing import Any

OK = "ok"
AMBER = "amber"
RED = "red"

AMBER_THRESHOLD_HOURS = 24
RED_THRESHOLD_HOURS = 24 * 7


def compute_freshness(report_date: _date, ingested_at: str | None = None, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    report_dt = datetime.combine(report_date, time.min, tzinfo=timezone.utc)
    age_hours = (now - report_dt).total_seconds() / 3600
    if age_hours > RED_THRESHOLD_HOURS:
        status = RED
    elif age_hours > AMBER_THRESHOLD_HOURS:
        status = AMBER
    else:
        status = OK

    ingested_display = ""
    if ingested_at:
        try:
            dt = datetime.fromisoformat(ingested_at)
            ingested_display = f" {dt.strftime('%H:%M')}"
        except ValueError:
            pass

    return {
        "report_date": report_date.isoformat(),
        "ingested_at": ingested_at,
        "age_hours": round(age_hours, 1),
        "status": status,
        "label": f"Stock report: {report_date.isoformat()}{ingested_display}",
    }


def no_report_freshness() -> dict[str, Any]:
    """Honest "data not available" shape — never a fabricated date when
    genuinely no report has ever been ingested."""
    return {
        "report_date": None,
        "ingested_at": None,
        "age_hours": None,
        "status": "unavailable",
        "label": "Stock report: not yet received",
    }

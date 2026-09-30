"""Deterministic period-over-period trend classification — Phase 32.

Splits a set of REAL dated observations into two calendar-time halves
("earlier" / "recent", split at the midpoint of the observed date range —
never by event count, which would bias toward wherever records happen to
cluster) and classifies the factual change between them.

The percentage-change threshold that separates STABLE from
INCREASING/DECREASING is NOT an MD-approved business rule — no such rule
exists anywhere in this codebase today. It is explicit, configurable
(agent_core.pattern_intelligence.models.ENGINEERING_DEFAULT_TREND_THRESHOLD_PCT),
and labeled ENGINEERING_DEFAULT in every provenance block it appears in —
never presented as a business/MD-approved threshold (Phase 32 Part 7).
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from agent_core.pattern_intelligence.models import (
    ENGINEERING_DEFAULT_ANOMALY_THRESHOLD_PCT,
    ENGINEERING_DEFAULT_TREND_THRESHOLD_PCT,
)

MIN_EVENTS_FOR_TREND = 4
MIN_SPAN_DAYS_FOR_TREND = 14


def _parse(iso_date: str) -> date:
    return date.fromisoformat(iso_date[:10])


def split_periods(dated_values: list[tuple[str, float]]) -> dict[str, Any] | None:
    """dated_values: (iso_date, value) pairs — value is whatever metric is
    being trended (1.0 per row for a count trend, the row's amount for an
    amount trend). Returns None when there is genuinely not enough real
    history to split into two meaningful, non-empty periods — callers must
    surface this as INSUFFICIENT_DATA, never guess."""
    if len(dated_values) < MIN_EVENTS_FOR_TREND:
        return None
    parsed = sorted((_parse(d), v) for d, v in dated_values)
    span_days = (parsed[-1][0] - parsed[0][0]).days
    if span_days < MIN_SPAN_DAYS_FOR_TREND:
        return None
    midpoint = parsed[0][0] + timedelta(days=span_days // 2)
    earlier = [v for d, v in parsed if d <= midpoint]
    recent = [v for d, v in parsed if d > midpoint]
    if not earlier or not recent:
        return None
    return {
        "period_1_start": parsed[0][0].isoformat(),
        "period_1_end": midpoint.isoformat(),
        "period_2_start": (midpoint + timedelta(days=1)).isoformat(),
        "period_2_end": parsed[-1][0].isoformat(),
        "period_1_count": len(earlier),
        "period_2_count": len(recent),
        "period_1_total": round(sum(earlier), 2),
        "period_2_total": round(sum(recent), 2),
    }


def classify_change(period_1_total: float, period_2_total: float, threshold_pct: float = ENGINEERING_DEFAULT_TREND_THRESHOLD_PCT) -> dict[str, Any]:
    if period_1_total == 0 and period_2_total == 0:
        return {"direction": "STABLE", "pct_change": 0.0}
    if period_1_total == 0:
        # No safe percentage can be computed from a zero base — the factual
        # observation is still "activity appeared where there was none".
        return {"direction": "INCREASING", "pct_change": None}
    pct_change = round(((period_2_total - period_1_total) / period_1_total) * 100, 1)
    if pct_change > threshold_pct:
        direction = "INCREASING"
    elif pct_change < -threshold_pct:
        direction = "DECREASING"
    else:
        direction = "STABLE"
    return {"direction": direction, "pct_change": pct_change}


def is_unusual_change(pct_change: float | None, threshold_pct: float = ENGINEERING_DEFAULT_ANOMALY_THRESHOLD_PCT) -> bool:
    """A separate, larger ENGINEERING_DEFAULT threshold than the ordinary
    trend threshold — flags a change large enough to be worth a human's
    attention, never an autonomous action, never a risk/anomaly score."""
    if pct_change is None:
        return False
    return abs(pct_change) > threshold_pct

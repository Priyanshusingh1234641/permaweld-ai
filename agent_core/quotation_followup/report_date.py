"""Quotation Follow-up — Asia/Kolkata 'today', Phase 58 Section 2/9.

Same fixed UTC+5:30 offset approach as
`agent_core.daily_reporting.report_store.today_ist()` (Phase 57) — India
has one timezone, no DST, so this never depends on host-local time or an
external tz database. A small, standalone copy rather than a cross-package
import from `daily_reporting` — the two features are unrelated beyond
sharing this one, trivial, already-proven calculation.
"""
from __future__ import annotations

from datetime import date as date_cls
from datetime import datetime, timedelta, timezone


def today_ist() -> date_cls:
    ist = timezone(timedelta(hours=5, minutes=30))
    return datetime.now(ist).date()

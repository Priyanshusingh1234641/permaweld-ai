"""Daily Business Reporting — computed report persistence, Phase 57.

Stores one computed daily report per report_date (upsert — regenerating
the same date never creates a duplicate, satisfying Section 7's
"prevent duplicate reports for the same date" at the storage layer, not
just the delivery layer). This is also how the NEXT day's "opening"
figures are found without asking the MD to re-enter them every morning:
`get_closing_as_of(date)` returns the most recent report strictly before
a given date, and `report_engine.py` (the caller) falls back to the
Section 2 `OpeningBalanceStore` only when no prior report exists yet.

Holds only aggregate figures (totals, customer/product-keyed numbers,
exception strings) — never a full copy of the sales/billing/outstanding/
stock source data (Section 2/9 data-minimization convention this
codebase already applies to `agent_core/llm/dataset.py`, `agent_core/llm/
outcomes.py`).
"""
from __future__ import annotations

import json
import threading
from datetime import date as date_cls
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "daily_reporting"
DEFAULT_STORE_FILE = "daily_reports.json"

MAX_REPORTS_KEPT = 400  # ~13 months of daily reports


class DailyReportStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._reports: dict[str, dict[str, Any]] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, dict[str, Any]]:
        if self._reports is not None:
            return self._reports
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._reports = raw if isinstance(raw, dict) else {}
            except (json.JSONDecodeError, OSError):
                self._reports = {}
        else:
            self._reports = {}
        return self._reports

    def _persist(self) -> None:
        reports = self._load()
        self._store_dir.mkdir(parents=True, exist_ok=True)
        # Keep only the most recent MAX_REPORTS_KEPT dates (sorted, since
        # dict insertion order isn't guaranteed to be chronological once a
        # date is re-generated/upserted).
        if len(reports) > MAX_REPORTS_KEPT:
            keep_dates = sorted(reports.keys())[-MAX_REPORTS_KEPT:]
            reports = {d: reports[d] for d in keep_dates}
            self._reports = reports
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(reports, f, indent=2, ensure_ascii=False, default=str)

    def upsert(self, report_date: str, report: dict[str, Any]) -> None:
        with self._lock:
            reports = self._load()
            reports[report_date] = report
            self._persist()

    def get(self, report_date: str) -> dict[str, Any] | None:
        with self._lock:
            return self._load().get(report_date)

    def get_closing_as_of(self, before_date: str) -> dict[str, Any] | None:
        """The most recent real report strictly before `before_date` —
        used as the next day's opening figures. Never returns a report
        dated on or after `before_date` (never looks into the future)."""
        with self._lock:
            reports = self._load()
            candidates = [d for d in reports if d < before_date]
            if not candidates:
                return None
            return reports[max(candidates)]

    def list_dates(self) -> list[str]:
        with self._lock:
            return sorted(self._load().keys())

    def reset(self) -> None:
        self._reports = None


_STORE: DailyReportStore | None = None


def get_daily_report_store() -> DailyReportStore:
    global _STORE
    if _STORE is None:
        _STORE = DailyReportStore()
    return _STORE


def today_ist() -> date_cls:
    """Asia/Kolkata 'today' — Section 6/7's required reporting timezone.
    Uses a fixed UTC+5:30 offset (India has a single, unchanging
    timezone/no DST) rather than depending on the host machine's local
    timezone or an external tz database, so this is correct regardless of
    where the process happens to run."""
    from datetime import datetime, timedelta, timezone

    ist = timezone(timedelta(hours=5, minutes=30))
    return datetime.now(ist).date()

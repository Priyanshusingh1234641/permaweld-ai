"""MD Morning Briefing persistence — MASTER TASK v3, Part 6.

Same date-keyed JSON upsert shape as `report_store.py`'s
`DailyReportStore` (Phase 57) — one cached briefing per IST calendar
date, so a scheduled 8:30 AM generation and a later on-demand fetch (the
MD opening the app) never recompute or disagree with each other for the
same day.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "daily_reporting"
DEFAULT_STORE_FILE = "morning_briefings.json"

MAX_KEPT = 400  # ~13 months


class MorningBriefingStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._data: dict[str, dict[str, Any]] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, dict[str, Any]]:
        if self._data is not None:
            return self._data
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._data = raw if isinstance(raw, dict) else {}
            except (json.JSONDecodeError, OSError):
                self._data = {}
        else:
            self._data = {}
        return self._data

    def _persist(self) -> None:
        data = self._load()
        self._store_dir.mkdir(parents=True, exist_ok=True)
        if len(data) > MAX_KEPT:
            keep = sorted(data.keys())[-MAX_KEPT:]
            data = {d: data[d] for d in keep}
            self._data = data
        tmp = self._path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False, default=str)
        tmp.replace(self._path)

    def upsert(self, date_str: str, briefing: dict[str, Any]) -> None:
        with self._lock:
            data = self._load()
            data[date_str] = briefing
            self._persist()

    def get(self, date_str: str) -> dict[str, Any] | None:
        with self._lock:
            return self._load().get(date_str)

    def reset(self) -> None:
        self._data = None


_STORE: MorningBriefingStore | None = None


def get_morning_briefing_store() -> MorningBriefingStore:
    global _STORE
    if _STORE is None:
        _STORE = MorningBriefingStore()
    return _STORE

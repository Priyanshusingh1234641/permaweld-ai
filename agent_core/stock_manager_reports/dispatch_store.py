"""Dispatch store — STEP 1's own finding: the "Billing & Dispatch"
sheet is a CUMULATIVE, append-only log for the whole fiscal year,
re-sent in full every morning, never a single day's delta. Every daily
import therefore re-sends rows this store has already seen — this
store UPSERTS by the real natural key (inv_date, inv_no), never
blindly appends, so a daily re-import is genuinely idempotent rather
than duplicating the whole fiscal year's history every day.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "stock_manager_reports"
DEFAULT_STORE_FILE = "dispatch.json"


def _natural_key(row: dict[str, Any]) -> str:
    return f"{row['inv_date']}|{row['inv_no']}"


class DispatchStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._records: dict[str, dict[str, Any]] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> None:
        if self._records is not None:
            return
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._records = {r["_key"]: r for r in raw}
            except (json.JSONDecodeError, OSError, KeyError):
                self._records = {}
        else:
            self._records = {}

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(list(self._records.values()), f, indent=2, ensure_ascii=False, default=str)
        tmp.replace(self._path)

    def ingest_rows(self, rows: list[dict[str, Any]], source_report_date: str) -> dict[str, int]:
        """Upserts every row by (inv_date, inv_no). Returns real
        {"new", "updated", "unchanged"} counts — never a fabricated
        "all imported" claim when most rows were already known from a
        prior day's cumulative report.

        Order-independent by design: a report's own `source_report_date`
        (never wall-clock import time) decides authority. The watched
        folder / upload page may process reports out of chronological
        order (a backfill, a re-uploaded older sample) — this must not
        let an OLDER report clobber a row already updated by a NEWER
        one. A row's content is only overwritten when the incoming
        report's date is >= the newest report date already recorded for
        that row; an out-of-order older report still widens the
        first/last-seen bookkeeping but never touches stored content."""
        with self._lock:
            self._load()
            new_count = updated_count = unchanged_count = 0
            for row in rows:
                key = _natural_key(row)
                existing = self._records.get(key)
                if existing is None:
                    entry = {**row, "_key": key, "_first_seen_report_date": source_report_date, "_last_seen_report_date": source_report_date}
                    self._records[key] = entry
                    new_count += 1
                    continue

                existing_first = existing.get("_first_seen_report_date", source_report_date)
                existing_last = existing.get("_last_seen_report_date", source_report_date)
                first_seen = min(existing_first, source_report_date)
                last_seen = max(existing_last, source_report_date)
                comparable_existing = {k: v for k, v in existing.items() if not k.startswith("_")}
                comparable_new = dict(row)

                if comparable_existing == comparable_new:
                    existing["_first_seen_report_date"] = first_seen
                    existing["_last_seen_report_date"] = last_seen
                    unchanged_count += 1
                elif source_report_date >= existing_last:
                    entry = {**row, "_key": key, "_first_seen_report_date": first_seen, "_last_seen_report_date": last_seen}
                    self._records[key] = entry
                    updated_count += 1
                else:
                    # Incoming report is OLDER than data already on file for this
                    # row — keep the newer content, just widen the bookkeeping.
                    existing["_first_seen_report_date"] = first_seen
                    existing["_last_seen_report_date"] = last_seen
                    unchanged_count += 1
            self._persist()
            return {"new": new_count, "updated": updated_count, "unchanged": unchanged_count}

    def list_all(self) -> list[dict[str, Any]]:
        with self._lock:
            self._load()
            return list(self._records.values())

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only."""
        self._records = None


_STORE: DispatchStore | None = None


def get_dispatch_store() -> DispatchStore:
    global _STORE
    if _STORE is None:
        _STORE = DispatchStore()
    return _STORE


def reset_dispatch_store() -> None:
    global _STORE
    _STORE = None

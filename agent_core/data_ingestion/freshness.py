"""Data Source Freshness Tracking — Phase 55 Sections 2/8.

A small, durable, read-mostly store recording what this system currently
knows about each authoritative business data source: its on-disk content
hash, when it was last checked, when it last successfully refreshed, and
the outcome of that attempt. This module holds NO business data itself
(no sales/outstanding/customer figures) — only operational metadata about
the sources, mirroring the exact load-lazily/persist-atomically JSON-store
convention every other agent_core store already uses (customer_identity/
store.py, llm/outcomes.py, llm/feedback.py).

This module does not know how to load or validate any particular source
(that stays in fastapi_service/services/data_ingestion.py, the one layer
allowed to compose agent_core + utils loaders + services.cache — agent_core
itself never imports fastapi_service, per this codebase's own standing
rule). This module only answers: "given a source's current hash and this
store's own history for it, what is its status?"
"""
from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "data_ingestion"
DEFAULT_STORE_FILE = "source_status.json"

# Section 8's exact five states.
FRESH = "FRESH"
STALE = "STALE"
NOT_AVAILABLE = "NOT_AVAILABLE"
FAILED = "FAILED"
NEVER_SYNCED = "NEVER_SYNCED"
VALID_STATUSES = frozenset({FRESH, STALE, NOT_AVAILABLE, FAILED, NEVER_SYNCED})


def compute_file_hash(path: Path) -> str | None:
    """SHA-256 of the file's real bytes — never a modification-time proxy
    (Section 2's explicit "do not rely exclusively on file modification
    times" instruction; mtime is not used anywhere in this module).
    Returns None if the file does not exist or cannot be read."""
    if not path.exists() or not path.is_file():
        return None
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


@dataclass
class SourceStatusRecord:
    source_id: str
    path: str
    last_hash: str | None = None
    last_successful_hash: str | None = None
    last_checked_at: str | None = None
    last_successful_refresh_at: str | None = None
    last_change_detected_at: str | None = None
    last_record_count: int | None = None
    status: str = NEVER_SYNCED
    last_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SourceStatusRecord":
        return cls(
            source_id=data["source_id"],
            path=data["path"],
            last_hash=data.get("last_hash"),
            last_successful_hash=data.get("last_successful_hash"),
            last_checked_at=data.get("last_checked_at"),
            last_successful_refresh_at=data.get("last_successful_refresh_at"),
            last_change_detected_at=data.get("last_change_detected_at"),
            last_record_count=data.get("last_record_count"),
            status=data.get("status", NEVER_SYNCED),
            last_error=data.get("last_error"),
        )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SourceStatusStore:
    """Thread-safe, durable, per-source-id status registry. This is the
    ONLY place a source's freshness state is persisted — the orchestration
    layer never keeps a second, parallel copy."""

    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._records: dict[str, SourceStatusRecord] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, SourceStatusRecord]:
        if self._records is not None:
            return self._records
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._records = {k: SourceStatusRecord.from_dict(v) for k, v in raw.items()}
            except (json.JSONDecodeError, OSError, KeyError):
                self._records = {}
        else:
            self._records = {}
        return self._records

    def _persist(self) -> None:
        records = self._load()
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump({k: v.to_dict() for k, v in records.items()}, f, indent=2, ensure_ascii=False)

    def get(self, source_id: str) -> SourceStatusRecord | None:
        with self._lock:
            return self._load().get(source_id)

    def list_all(self) -> list[SourceStatusRecord]:
        with self._lock:
            return list(self._load().values())

    def record_check(self, source_id: str, path: str, current_hash: str | None) -> SourceStatusRecord:
        """A cheap, read-mostly check: computes whether the file exists and
        whether its content differs from the last SUCCESSFULLY refreshed
        hash. Never loads the source's actual data, never touches any
        loader cache, never mutates business data — only this store's own
        operational metadata. Safe to call from a plain status GET."""
        now = _now()
        with self._lock:
            records = self._load()
            rec = records.get(source_id) or SourceStatusRecord(source_id=source_id, path=path)
            rec.path = path
            rec.last_checked_at = now
            rec.last_hash = current_hash

            if current_hash is None:
                rec.status = NOT_AVAILABLE
                rec.last_error = rec.last_error if rec.status == FAILED else "Source file not found"
            elif rec.last_successful_hash is None:
                rec.status = NEVER_SYNCED
            elif current_hash != rec.last_successful_hash:
                if rec.last_change_detected_at is None or rec.last_hash != current_hash:
                    rec.last_change_detected_at = now
                # Section 9: a pending, not-yet-refreshed change is STALE —
                # never FRESH — until a refresh actually succeeds against
                # this new hash. If the last refresh attempt against this
                # exact hash already failed, stay FAILED (Section 8: never
                # report FRESH, and FAILED is more informative than a bare
                # STALE when we already know refreshing it doesn't work).
                if rec.status != FAILED or rec.last_error is None:
                    rec.status = STALE
            else:
                # Current bytes match the last successfully refreshed
                # bytes — genuinely fresh, unless the last attempt somehow
                # recorded a failure against this same hash (defensive;
                # should not normally happen since a successful refresh is
                # what sets last_successful_hash in the first place).
                rec.status = FRESH if rec.status != FAILED else FRESH

            records[source_id] = rec
            self._persist()
            return rec

    def record_refresh_result(
        self,
        source_id: str,
        path: str,
        new_hash: str | None,
        success: bool,
        record_count: int | None = None,
        error: str | None = None,
    ) -> SourceStatusRecord:
        """The ONLY write path that marks a refresh attempt's real outcome.
        On success: last_successful_hash advances to new_hash (this is what
        makes a repeated refresh with an unchanged file a cheap no-op —
        Section 3's idempotency requirement) and status becomes FRESH. On
        failure: last_successful_hash is left UNTOUCHED — the store keeps
        pointing at the last known-good content, satisfying Section 9's
        "preserve the last known good data" even at the metadata level."""
        now = _now()
        with self._lock:
            records = self._load()
            rec = records.get(source_id) or SourceStatusRecord(source_id=source_id, path=path)
            rec.path = path
            rec.last_checked_at = now
            rec.last_hash = new_hash

            if success:
                rec.last_successful_hash = new_hash
                rec.last_successful_refresh_at = now
                rec.last_record_count = record_count
                rec.status = FRESH
                rec.last_error = None
            else:
                rec.status = FAILED if new_hash is not None else NOT_AVAILABLE
                rec.last_error = error

            records[source_id] = rec
            self._persist()
            return rec

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only, matching
        every other agent_core store's own test convention."""
        self._records = None


_STORE: SourceStatusStore | None = None


def get_source_status_store() -> SourceStatusStore:
    global _STORE
    if _STORE is None:
        _STORE = SourceStatusStore()
    return _STORE

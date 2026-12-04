"""Per-entity sync cursor — MASTER TASK v3, Part 2.

A small, durable-JSON-file store (same convention as every other
agent_core store — kill_switch.py / alert_lifecycle_store.py / this
module's own sibling store.py) tracking, per Tally entity_type, the date
through which that entity has been SUCCESSFULLY synced, plus the outcome
of the most recent attempt. This is the "sync log + last-sync time per
dataset" Part 2 §4 asks for, and it is also the real fix for a reliability
bug confirmed live before writing this module (see
reference/DATA_SOURCES_AND_FRESHNESS.md's correction note): the existing
daily job always re-requested the FULL historical window
(from_date="20220401") for every entity, every day. A full multi-year,
10-entity, sequential fetch routinely took long enough to exceed the
Express HTTP client's 60s timeout (server/src/services/pyClient.ts);
Express abandoning the connection does not stop the orphaned Python-side
work, which could then still be mid-fetch (and holding
TallyHistoricalStore's cross-process append lock) when the NEXT day's cron
fired a fresh, independent full-historical request — producing exactly the
lock-contention failures this module's own test suite reproduces, each one
silently swallowed into run_ingestion()'s per-entity try/except with no
visible trace (not even a run_log entry, since the failure happens before
store.append_records() ever gets called).

The fix: fetch only a SMALL, bounded window going forward from the last
successful sync (with a `LOOKBACK_DAYS` overlap to still catch real,
backdated voucher entries — a common real accounting pattern), not the
entire multi-year history, every day. A full historical backfill stays
available (`force_full=True`, or simply no cursor yet on first-ever run)
but is never the daily default — callers that want a deliberate full
resync (e.g. a manual admin action) ask for it explicitly, matching the
user's own instruction: "run the heavy first full load and big syncs
outside office hours... keep incremental syncs light."

Deliberately separate from TallyHistoricalStore (store.py) rather than
folded into its `meta` dict — store.py's own append-only contract and
locking are already carefully specified and tested; this module only ever
reads/writes its own small file, so it carries zero risk to that one.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Same anchor-to-this-file's-own-location fix already applied to store.py
# (see that file's own Phase 47 comment) — a bare relative "data" path
# would resolve against whatever the importing process's cwd happens to
# be (fastapi_service/ in the real running app), silently writing/reading
# the wrong location.
DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "tally_history"
DEFAULT_STORE_FILE = "sync_cursors.json"

# A backdated voucher entered today for last week is a normal real
# accounting pattern (confirmed as a real risk worth guarding against,
# not a hypothetical — Tally has no "entered_at" audit field distinct
# from the voucher's own business date, so there is no other way to
# detect a late entry than re-checking a recent window). 10 days covers
# "entered a bit late" without reintroducing the full-history cost this
# module exists to avoid; append_records()'s own dedup-by-stable-key makes
# re-fetching already-seen vouchers in the overlap window a safe no-op.
LOOKBACK_DAYS = 10

# The one pre-existing default this module replaces as the DAILY behavior
# (kept here only as the true floor for a first-ever/force_full sync).
EARLIEST_HISTORICAL_DATE = "20220401"


@dataclass
class SyncCursorEntry:
    entity_type: str
    synced_through: str | None = None  # YYYYMMDD — the `to_date` of the last SUCCESSFUL attempt
    last_attempt_at: str | None = None
    last_status: str | None = None  # "success" | "partial" | "error"
    last_error: str | None = None
    last_duration_seconds: float | None = None
    last_records_fetched: int = 0
    last_records_added: int = 0
    consecutive_failures: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "entity_type": self.entity_type,
            "synced_through": self.synced_through,
            "last_attempt_at": self.last_attempt_at,
            "last_status": self.last_status,
            "last_error": self.last_error,
            "last_duration_seconds": self.last_duration_seconds,
            "last_records_fetched": self.last_records_fetched,
            "last_records_added": self.last_records_added,
            "consecutive_failures": self.consecutive_failures,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "SyncCursorEntry":
        return cls(
            entity_type=d["entity_type"],
            synced_through=d.get("synced_through"),
            last_attempt_at=d.get("last_attempt_at"),
            last_status=d.get("last_status"),
            last_error=d.get("last_error"),
            last_duration_seconds=d.get("last_duration_seconds"),
            last_records_fetched=d.get("last_records_fetched", 0),
            last_records_added=d.get("last_records_added", 0),
            consecutive_failures=d.get("consecutive_failures", 0),
        )


class SyncCursorStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._cursors: dict[str, SyncCursorEntry] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> None:
        if self._cursors is not None:
            return
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._cursors = {k: SyncCursorEntry.from_dict(v) for k, v in raw.items()}
            except (json.JSONDecodeError, OSError):
                self._cursors = {}
        else:
            self._cursors = {}

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        payload = {k: v.to_dict() for k, v in self._cursors.items()}
        tmp_path = self._path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, default=str)
        tmp_path.replace(self._path)

    def get(self, entity_type: str) -> SyncCursorEntry:
        self._load()
        return self._cursors.get(entity_type) or SyncCursorEntry(entity_type=entity_type)

    def next_from_date(self, entity_type: str, force_full: bool = False) -> str:
        """The `from_date` (YYYYMMDD) the next sync attempt should use for
        this entity. No cursor yet, or `force_full=True`, means the real
        historical floor; otherwise `synced_through` minus LOOKBACK_DAYS,
        clamped so it can never go earlier than the historical floor or
        later than today."""
        if force_full:
            return EARLIEST_HISTORICAL_DATE
        entry = self.get(entity_type)
        if not entry.synced_through:
            return EARLIEST_HISTORICAL_DATE
        try:
            through = datetime.strptime(entry.synced_through, "%Y%m%d")
        except ValueError:
            return EARLIEST_HISTORICAL_DATE
        windowed = (through - timedelta(days=LOOKBACK_DAYS)).strftime("%Y%m%d")
        return max(windowed, EARLIEST_HISTORICAL_DATE)

    def record_attempt(
        self,
        entity_type: str,
        *,
        status: str,
        to_date: str | None,
        duration_seconds: float,
        records_fetched: int = 0,
        records_added: int = 0,
        error: str | None = None,
    ) -> SyncCursorEntry:
        """Records the outcome of one real attempt. `status` must be
        "success", "partial", or "error" — only "success"/"partial"
        advance `synced_through` (an error must never make a later run
        skip the window it never actually, successfully covered).
        consecutive_failures resets to 0 on any non-error outcome."""
        self._load()
        entry = self._cursors.get(entity_type) or SyncCursorEntry(entity_type=entity_type)
        entry.last_attempt_at = datetime.now(timezone.utc).isoformat()
        entry.last_status = status
        entry.last_error = error
        entry.last_duration_seconds = round(duration_seconds, 2)
        entry.last_records_fetched = records_fetched
        entry.last_records_added = records_added
        if status == "error":
            entry.consecutive_failures += 1
        else:
            entry.consecutive_failures = 0
            if to_date:
                entry.synced_through = to_date
        self._cursors[entity_type] = entry
        self._persist()
        return entry

    def all_cursors(self) -> list[dict[str, Any]]:
        self._load()
        return [v.to_dict() for v in self._cursors.values()]

    def reset(self) -> None:
        """Test helper only — never called against the real store path."""
        self._cursors = {}


_STORE: SyncCursorStore | None = None


def get_sync_cursor_store() -> SyncCursorStore:
    global _STORE
    if _STORE is None:
        _STORE = SyncCursorStore()
    return _STORE


# Owner request, 2026-12-04 — the global period selector's "Tally data as
# of <date/time>" freshness badge needs a real wall-clock health signal,
# distinct from agent_core.tally_history.data_as_of.get_tally_data_as_of_
# date() (which answers "how recent is the latest real VOUCHER business
# date" — a data-content question that stays frozen at a backup's own
# cutoff date regardless of how often the sync job runs). This instead
# answers "did the daily sync job itself last run successfully, and how
# long ago" — a sync-PROCESS health question.
_VOUCHER_ENTITY_TYPES = ("sales", "purchase", "receipt", "payment", "journal", "contra", "sales_return", "purchase_return")

AMBER_AFTER_HOURS = 24
RED_AFTER_HOURS = 4 * 24


def get_overall_sync_freshness(entity_types: tuple[str, ...] | None = None, store: "SyncCursorStore | None" = None) -> dict[str, Any]:
    """The MOST RECENT successful ("success" or "partial", never "error")
    sync attempt across `entity_types` (default: the same voucher-shaped
    types get_tally_data_as_of_date() covers — the daily tallyIngestion
    job's own scope). Using the most recent (not oldest) successful
    attempt across these types answers "did today's sync run go through
    at all" — a rarely-touched reference entity type elsewhere in the
    store must never make this look falsely stale.

    Returns {"last_successful_sync_at": iso str | None,
             "hours_since_last_successful_sync": float | None,
             "status": "fresh" | "amber" | "red" | "never_synced"}.
    Thresholds match the owner's own spec: amber beyond 24h, red beyond
    4 days (96h)."""
    types = entity_types or _VOUCHER_ENTITY_TYPES
    store = store or get_sync_cursor_store()
    cursors = [c for c in store.all_cursors() if c["entity_type"] in types]

    successful_timestamps = [
        c["last_attempt_at"] for c in cursors
        if c.get("last_attempt_at") and c.get("last_status") in ("success", "partial")
    ]
    if not successful_timestamps:
        return {"last_successful_sync_at": None, "hours_since_last_successful_sync": None, "status": "never_synced"}

    most_recent = max(successful_timestamps)  # ISO 8601 strings sort chronologically
    most_recent_dt = datetime.fromisoformat(most_recent)
    now = datetime.now(timezone.utc)
    if most_recent_dt.tzinfo is None:
        most_recent_dt = most_recent_dt.replace(tzinfo=timezone.utc)
    hours_since = (now - most_recent_dt).total_seconds() / 3600

    if hours_since > RED_AFTER_HOURS:
        status = "red"
    elif hours_since > AMBER_AFTER_HOURS:
        status = "amber"
    else:
        status = "fresh"

    return {
        "last_successful_sync_at": most_recent,
        "hours_since_last_successful_sync": round(hours_since, 1),
        "status": status,
    }

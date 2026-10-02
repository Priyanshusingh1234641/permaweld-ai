"""DailySnapshotStore — Smart Features Phase 2.

Storage decision (documented in full in DAILY_SNAPSHOT_DATA_MODEL.md):
a plain JSON file, `data/agent_reports/daily_snapshots.json`, reusing the
exact durable-JSON convention already established by
`agent_core/integrations/activity_logging.py`, `agent_core/operations/
kill_switch.py`, and `agent_core/actions/safe_action_executor.py`'s
`SafeActionRecordStore` — all three already persist agent_core state as a
plain JSON file under `data/agent_reports/`, none use SQLite. A new SQLite
table was considered and rejected: `data/permaweld.db` is documented
elsewhere (SMART_STOCK_DATA_AUDIT.md, OUTSTANDING_INTELLIGENCE_AUDIT.md) as
a separate, already-known-STALE, sync-only artifact tied to the legacy
forecasting/import-planning pipeline — writing a new authoritative-snapshot
table into that same file would risk exactly the "which source is this"
confusion the Data Authority Rule exists to prevent. At one snapshot per
day, a JSON file holds years of history in a few hundred KB — no query
engine is needed for "list all" or "get the two most recent".

Shape on disk: a dict keyed by ISO date string (`"YYYY-MM-DD"`), NOT a
growing array. This is the idempotency mechanism itself (Phase 2's Option
A — "update the same daily snapshot safely"): a second capture for a date
that already has a record overwrites that one entry; the data structure
makes a second, conflicting "official" record for the same date impossible
to represent, let alone create.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# Phase 65 — found via the same class of bug Phase 45 already fixed once
# for agent_core/customer_identity/store.py: this was a bare relative
# Path("data") / "agent_reports", resolved against the *process's* cwd.
# The real FastAPI service runs with cwd=fastapi_service/, so every real
# daily snapshot capture was silently writing into
# fastapi_service/data/agent_reports/daily_snapshots.json instead of the
# repo-root data/agent_reports/ every test, and any repo-root-run code,
# actually reads from — confirmed live: a real 2026-10-02 snapshot (real
# outstanding/inventory/sales figures) was sitting in the former, not the
# latter. Anchored to this file's own location the same way
# customer_identity/store.py already is (agent_core/snapshots/
# daily_snapshot_store.py -> parents[2] == repo root) so the result no
# longer depends on the importing process's cwd.
DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "agent_reports"
DEFAULT_STORE_FILE = "daily_snapshots.json"


class DailySnapshotStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load_all(self) -> dict[str, dict[str, Any]]:
        path = self._path
        if not path.exists():
            return {}
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (json.JSONDecodeError, OSError):
            return {}

    def _persist_all(self, snapshots: dict[str, dict[str, Any]]) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(snapshots, f, indent=2, default=str)

    def upsert(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        """Idempotent by `snapshot["snapshot_date"]`. A first capture for a
        date sets `created_at`; every subsequent capture for that same date
        (Option A — see module docstring) preserves the original
        `created_at` but replaces every other field, including
        `updated_at`, with the freshly recomputed values. Never appends a
        second record for a date already present."""
        date_key = snapshot["snapshot_date"]
        all_snapshots = self._load_all()
        existing = all_snapshots.get(date_key)

        record = dict(snapshot)
        record["updated_at"] = snapshot.get("captured_at")
        record["created_at"] = existing["created_at"] if existing else snapshot.get("captured_at")

        all_snapshots[date_key] = record
        self._persist_all(all_snapshots)
        return record

    def get(self, snapshot_date: str) -> dict[str, Any] | None:
        return self._load_all().get(snapshot_date)

    def list_sorted(self) -> list[dict[str, Any]]:
        """Oldest first."""
        all_snapshots = self._load_all()
        return [all_snapshots[key] for key in sorted(all_snapshots.keys())]

    def get_latest_two(self) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """(latest, previous) — either or both may be None. Deliberately
        "the two most recent snapshots that exist", not "today vs
        yesterday": if a day was skipped, this still returns a genuine
        comparison against the most recent snapshot that actually exists,
        labeled with its real date — never a fabricated gap-filled one."""
        ordered = self.list_sorted()
        if not ordered:
            return None, None
        if len(ordered) == 1:
            return ordered[-1], None
        return ordered[-1], ordered[-2]

    def count(self) -> int:
        return len(self._load_all())


_STORE: DailySnapshotStore | None = None


def get_snapshot_store() -> DailySnapshotStore:
    global _STORE
    if _STORE is None:
        _STORE = DailySnapshotStore()
    return _STORE

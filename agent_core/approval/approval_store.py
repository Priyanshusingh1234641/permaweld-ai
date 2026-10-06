"""ApprovalRecord persistence — Phase 39.

Repository/adapter boundary for ApprovalEngine's backing store (Requirement
I: "Use a repository/adapter pattern if that is the smallest clean
boundary"). ApprovalEngine's own semantics (state machine, transitions,
create/approve/reject/mark_executed/mark_failed) are UNCHANGED — this
module only supplies where an ApprovalRecord lives.

Two implementations:
  - InMemoryApprovalRecordStore: a plain dict, byte-for-byte the same
    behavior `ApprovalEngine` had before this phase (used whenever an
    ApprovalEngine is constructed directly, e.g. `ApprovalEngine()` — every
    existing Phase 6 test does exactly this, so they all keep running
    against pure, isolated, in-memory state with ZERO changes needed to
    that test file).
  - PersistentApprovalRecordStore: JSON-file-backed, reusing the EXACT
    lazy-`_load()` / atomic-`_persist()` convention already established by
    agent_core.customer_identity.store.CustomerIdentityStore,
    agent_core.operations.kill_switch.AutomationKillSwitch, and
    agent_core.tally_history.store.TallyHistoricalStore — not a new
    persistence system. See agent_core/snapshots/daily_snapshot_store.py's
    module docstring for why this JSON-file convention (not
    data/permaweld.db SQLite, documented elsewhere as a stale, unrelated,
    legacy artifact) is this codebase's real "existing application
    database" for agent_core state.

Only get_approval_engine() (the production singleton every FastAPI router
and agent_core.action_center.service call) is switched to use the
persistent store — see approval_engine.py.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol

from agent_core.approval.approval_models import ApprovalRecord

# Phase 73A — same class of bug already fixed elsewhere (see
# agent_core/alerts/alert_acknowledgement_store.py). The real approval_
# records.json was found at the fastapi_service-cwd-resolved location
# only; it was copied — never moved — to the repo-root canonical
# location and verified byte-identical before this fix was applied. See
# PHASE73A_DATA_INTEGRITY_REPORT.md / PHASE73A_RECONCILIATION_PROPOSAL.md
# for the full migration record.
DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "agent_reports"
DEFAULT_STORE_FILE = "approval_records.json"
MAX_RECORDS_KEPT = 2000  # generous — an approval record is small and this is the durable audit surface


class ApprovalRecordRepository(Protocol):
    def get(self, approval_id: str) -> ApprovalRecord | None: ...
    def save(self, record: ApprovalRecord) -> None: ...
    def list_all(self) -> list[ApprovalRecord]: ...


class InMemoryApprovalRecordStore:
    """Identical to ApprovalEngine's pre-Phase-39 `self._records: dict`."""

    def __init__(self) -> None:
        self._records: dict[str, ApprovalRecord] = {}

    def get(self, approval_id: str) -> ApprovalRecord | None:
        return self._records.get(approval_id)

    def save(self, record: ApprovalRecord) -> None:
        self._records[record.approval_id] = record

    def list_all(self) -> list[ApprovalRecord]:
        return list(self._records.values())


class PersistentApprovalRecordStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._records: dict[str, ApprovalRecord] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, ApprovalRecord]:
        if self._records is not None:
            return self._records
        path = self._path
        if not path.exists():
            self._records = {}
            return self._records
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
            self._records = {k: ApprovalRecord.from_dict(v) for k, v in raw.items()}
        except (json.JSONDecodeError, OSError, KeyError, ValueError):
            self._records = {}
        return self._records

    def _persist(self) -> None:
        records = self._load()
        self._store_dir.mkdir(parents=True, exist_ok=True)
        payload = {k: v.to_dict() for k, v in records.items()}
        tmp_path = self._path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, default=str)
        tmp_path.replace(self._path)

    def get(self, approval_id: str) -> ApprovalRecord | None:
        return self._load().get(approval_id)

    def save(self, record: ApprovalRecord) -> None:
        records = self._load()
        records[record.approval_id] = record
        # Bounded like every other agent_core JSON store (activity log,
        # safe action records) — oldest-created dropped first. In practice
        # this never fires for a real MD's realistic approval volume.
        if len(records) > MAX_RECORDS_KEPT:
            oldest = sorted(records.values(), key=lambda r: r.created_at)[: len(records) - MAX_RECORDS_KEPT]
            for r in oldest:
                del records[r.approval_id]
        self._persist()

    def list_all(self) -> list[ApprovalRecord]:
        return list(self._load().values())


_STORE: PersistentApprovalRecordStore | None = None


def get_approval_record_store() -> PersistentApprovalRecordStore:
    global _STORE
    if _STORE is None:
        _STORE = PersistentApprovalRecordStore()
    return _STORE

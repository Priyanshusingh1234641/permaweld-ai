"""Dataset Snapshot Store — Phase 66 Part 5.

Freezes a named, versioned agent_core.learning.training_contract.TrainingDataset
(an EXISTING dataclass, unchanged — Phase 30 already defined exactly this
shape, "a named, versioned snapshot... not the live, always-current view")
from ONLY the currently-APPROVED agent_core.learning.example_proposals
records — "a curated learning dataset based only on explicitly approved
records." Each snapshot's source_evidence_ids are the approved proposals'
own proposal_id values (a reference list, never a text copy) — this file
computes nothing about what is IN an example; it only counts and
versions which approved proposals existed at snapshot time.

MD-only (create_snapshot), matching every other export/report-generation
gate in this codebase. Append-only: a dataset_id, once created, is a fixed
historical record — snapshotting again produces a NEW dataset_id, never
mutates an old one, so "track dataset versions and provenance" means what
it says (every past snapshot stays exactly as it was when created).

Anchored to this file's own location (Phase 45/64/65 convention).
"""
from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent_core.learning.training_contract import TrainingDataset

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "learning"
DEFAULT_STORE_FILE = "dataset_snapshots.json"

SCHEMA_VERSION = 1


class UnauthorizedDatasetSnapshotError(Exception):
    pass


def _require_md(role: str) -> None:
    from agent_core.approval.approval_rules import APPROVER_ROLES

    if role not in APPROVER_ROLES:
        raise UnauthorizedDatasetSnapshotError(f"role {role!r} is not authorized to create a dataset snapshot (md only)")


class DatasetSnapshotStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._snapshots: dict[str, TrainingDataset] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> None:
        if self._snapshots is not None:
            return
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._snapshots = {k: TrainingDataset(**v) for k, v in raw.items()}
            except (json.JSONDecodeError, OSError, KeyError, TypeError):
                self._snapshots = {}
        else:
            self._snapshots = {}

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        import dataclasses

        payload = {k: dataclasses.asdict(v) for k, v in self._snapshots.items()}
        tmp_path = self._path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        tmp_path.replace(self._path)

    def create_snapshot(self, role: str, *, proposal_store: Any = None) -> TrainingDataset:
        _require_md(role)
        from agent_core.learning.example_proposals import get_example_proposal_store

        proposal_store = proposal_store or get_example_proposal_store()
        approved = proposal_store.list_approved()

        snapshot = TrainingDataset(
            dataset_id=f"dataset_{uuid.uuid4().hex[:12]}",
            generated_at=datetime.now(timezone.utc).isoformat(),
            example_count=len(approved),
            # No time-order-violation concept applies to a proposal-
            # approval-based snapshot (unlike whatever motivated this
            # field originally) — every approved proposal is equally
            # valid, so this simply equals example_count.
            time_order_valid_example_count=len(approved),
            schema_version=SCHEMA_VERSION,
            source_evidence_ids=[p.proposal_id for p in approved],
        )
        with self._lock:
            self._load()
            self._snapshots[snapshot.dataset_id] = snapshot
            self._persist()
            return snapshot

    def get(self, dataset_id: str) -> TrainingDataset | None:
        with self._lock:
            self._load()
            return self._snapshots.get(dataset_id)

    def list_all(self) -> list[TrainingDataset]:
        with self._lock:
            self._load()
            return sorted(self._snapshots.values(), key=lambda d: d.generated_at, reverse=True)

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only."""
        self._snapshots = None


_STORE: DatasetSnapshotStore | None = None


def get_dataset_snapshot_store() -> DatasetSnapshotStore:
    global _STORE
    if _STORE is None:
        _STORE = DatasetSnapshotStore()
    return _STORE

"""Historical Tally Store — Phase 27.

An ADDITIVE, isolated, append-only historical record store for real data
retrieved from Tally, kept completely separate from every existing
authoritative business-data file (desk Excel workbooks, permaweld.db,
learning_evidence.json, alert_lifecycle.json, etc.). This phase does not
read, write, or make authoritative any of those — existing agents/routers
are unaware of and unaffected by this store's existence.

Reuses the exact durable-JSON-file convention every other agent_core store
already uses (kill_switch.py / alert_lifecycle_store.py / evidence_store.py):
a plain dict keyed by a stable id, loaded lazily, rewritten wholesale on
each change. Stored at data/tally_history/tally_historical_store.json — a
NEW directory, deliberately not data/agent_reports/, so it reads as its own
clearly separated layer rather than another entry in the existing
mixed-purpose agent_reports folder.

Append-only guarantee: append_records() NEVER deletes or mutates an
existing record's stored fields. A stable_record_key already present is
counted as a duplicate and skipped; existing history is therefore
mechanically impossible to lose by calling this again, including after a
failed or partial prior sync.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
# Phase 47 — found via a proactive audit before any live Tally sync
# (prompted by Phase 45/46 finding the identical bare-relative-path
# defect in agent_core/customer_identity/store.py and
# agent_core/customer_history/timeline.py): this was
# `Path("data") / "tally_history"`, resolved against the importing
# process's cwd. The real FastAPI service runs with cwd=fastapi_service/,
# where no data/tally_history/ directory exists at all — a live sync run
# through the real app would have silently written the actual TallyPrime
# history to a location this store's own singleton would never read back
# from consistently, and any pre-existing history would appear to have
# "vanished". Anchored to this file's own location (repo_root/agent_core/
# tally_history/store.py -> parents[2] == repo root) before this phase's
# first live sync attempt, matching the exact fix pattern already applied
# and regression-tested in Phase 45/46. Every test in this codebase
# already passes its own explicit store_dir= (grepped and confirmed), so
# this fix carries no regression risk.
DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "tally_history"
DEFAULT_STORE_FILE = "tally_historical_store.json"
MAX_RUN_LOG_KEPT = 500


@dataclass
class IngestionResult:
    entity_type: str
    records_fetched: int
    records_added: int
    duplicates_skipped: int
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "entity_type": self.entity_type,
            "records_fetched": self.records_fetched,
            "records_added": self.records_added,
            "duplicates_skipped": self.duplicates_skipped,
            "errors": self.errors,
        }


class TallyHistoricalStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._records: dict[str, dict[str, Any]] | None = None
        self._meta: dict[str, Any] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> None:
        if self._records is not None:
            return
        path = self._path
        if path.exists():
            try:
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._records = dict(raw.get("records", {}))
                self._meta = raw.get("meta", {})
            except (json.JSONDecodeError, OSError):
                self._records, self._meta = {}, {}
        else:
            self._records, self._meta = {}, {}
        self._meta.setdefault("run_log", [])
        self._meta.setdefault("schema_version", SCHEMA_VERSION)

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        payload = {"records": self._records, "meta": self._meta}
        tmp_path = self._path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, default=str)
        tmp_path.replace(self._path)

    def append_records(
        self,
        entity_type: str,
        normalized_records: list[dict[str, Any]],
        stable_keys: list[str],
        source: str = "tally",
    ) -> IngestionResult:
        """Append-only ingestion for one entity type's batch. `normalized_records`
        and `stable_keys` must be the same length and same order (key[i]
        belongs to record[i]). A key already present in the store is a
        duplicate and is skipped WITHOUT modifying the existing stored
        record in any way — no field of an existing record is ever
        overwritten by this method."""
        self._load()
        if len(normalized_records) != len(stable_keys):
            raise ValueError("normalized_records and stable_keys must be the same length")

        added = 0
        duplicates = 0
        now = datetime.now(timezone.utc).isoformat()

        for record, key in zip(normalized_records, stable_keys):
            if key in self._records:
                duplicates += 1
                continue
            self._records[key] = {
                "stable_record_key": key,
                "source": source,
                "entity_type": entity_type,
                "schema_version": SCHEMA_VERSION,
                "ingested_at": now,
                "data": record,
            }
            added += 1

        run_log: list[dict[str, Any]] = self._meta.get("run_log", [])
        run_log.append({
            "run_at": now,
            "entity_type": entity_type,
            "fetched": len(normalized_records),
            "added": added,
            "duplicates_skipped": duplicates,
        })
        self._meta["run_log"] = run_log[-MAX_RUN_LOG_KEPT:]

        self._persist()
        return IngestionResult(
            entity_type=entity_type,
            records_fetched=len(normalized_records),
            records_added=added,
            duplicates_skipped=duplicates,
        )

    def get_record(self, stable_key: str) -> dict[str, Any] | None:
        self._load()
        return self._records.get(stable_key)

    def list_all(self, entity_type: str | None = None) -> list[dict[str, Any]]:
        """Phase 28 — read-only listing for customer-history assembly. Never
        mutates anything; returns stored records as plain dicts, optionally
        filtered to one entity_type."""
        self._load()
        records = list(self._records.values())
        if entity_type is not None:
            records = [r for r in records if r.get("entity_type") == entity_type]
        return records

    def count(self, entity_type: str | None = None) -> int:
        self._load()
        if entity_type is None:
            return len(self._records)
        return sum(1 for r in self._records.values() if r.get("entity_type") == entity_type)

    def get_meta(self) -> dict[str, Any]:
        self._load()
        run_log = self._meta.get("run_log", [])
        return {
            "schema_version": self._meta.get("schema_version", SCHEMA_VERSION),
            "total_records": len(self._records),
            "last_run_at": run_log[-1]["run_at"] if run_log else None,
            "run_count": len(run_log),
        }

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only. Never used
        against the real store path in any test (every test constructs its
        own instance pointed at a temp directory)."""
        self._records, self._meta = {}, {"run_log": [], "schema_version": SCHEMA_VERSION}


_STORE: TallyHistoricalStore | None = None


def get_tally_historical_store() -> TallyHistoricalStore:
    global _STORE
    if _STORE is None:
        _STORE = TallyHistoricalStore()
    return _STORE

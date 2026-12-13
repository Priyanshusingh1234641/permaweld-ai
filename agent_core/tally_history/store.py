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

from filelock import FileLock, Timeout as FileLockTimeout

# Complete TallyPrime Data Extraction phase — cross-process concurrency
# fix. How a real session loses data this way, confirmed live: this
# store is a per-process singleton (get_tally_historical_store() below)
# whose _load() reads the file from disk only ONCE per process lifetime
# (see the `if self._records is not None: return` guard) and then
# trusts that in-memory copy forever. A SEPARATE, short-lived script
# (e.g. a one-off classification run) can start, load, append, and
# persist its own new records successfully — but a long-running batch
# process that was ALREADY running (and had therefore already loaded
# its own, now-stale, in-memory copy before the short-lived script ever
# ran) will, on its own next append_records() call, write ITS stale
# in-memory records dict back over the real file — silently erasing the
# short-lived script's writes. Reproduced directly this phase: 870
# freshly-written classification records vanished exactly this way.
#
# Fix: append_records() — the only method that ever writes — now holds
# an OS-level, cross-process file lock (filelock, already a transitive
# dependency in this environment; pinned directly in requirements.txt
# by this phase so it is never an accidental/undeclared one) around the
# ENTIRE read-merge-write sequence, and inside that lock ALWAYS re-reads
# the current on-disk content fresh via _force_reload() — never the
# process's possibly-stale cached `_records` — before merging in new
# records. Read-only methods (list_all/count/get_meta/get_record) are
# deliberately left alone: they still use the lazy, once-per-process
# cache (a read seeing slightly stale data within one long-running
# process is a pre-existing, far lower-severity characteristic than a
# write silently destroying another process's data, and fixing it is a
# larger, separate change this phase does not attempt).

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
# Generous but bounded — a slow concurrent writer (e.g. mid-write of a
# very large batch) should still finish within this window; a genuinely
# stuck/crashed lock-holder must never block forever.
APPEND_LOCK_TIMEOUT_SECONDS = 60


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

    @property
    def _lock_path(self) -> Path:
        return self._path.with_suffix(".lock")

    def _read_from_disk(self) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
        """Always reads fresh from disk — never the cache. The one place
        both _load() and _force_reload() below actually touch the
        filesystem, so the "corrupt/missing file -> empty store" fallback
        is defined exactly once."""
        path = self._path
        if path.exists():
            try:
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
                records = dict(raw.get("records", {}))
                meta = raw.get("meta", {})
            except (json.JSONDecodeError, OSError):
                records, meta = {}, {}
        else:
            records, meta = {}, {}
        meta.setdefault("run_log", [])
        meta.setdefault("schema_version", SCHEMA_VERSION)
        return records, meta

    def _load(self) -> None:
        """Lazy, once-per-process-lifetime cache for READ-ONLY callers
        (list_all/count/get_meta/get_record). Never used by
        append_records() — see _force_reload()."""
        if self._records is not None:
            return
        self._records, self._meta = self._read_from_disk()

    def _force_reload(self) -> None:
        """Unconditionally re-reads the current on-disk state, discarding
        any cached copy — the fix for the cross-process staleness bug
        documented in this module's own header. Callers MUST hold
        self._lock_path (see append_records()) before calling this, so
        the file can't change again between this read and the write that
        follows it."""
        self._records, self._meta = self._read_from_disk()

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
        overwritten by this method.

        Holds a cross-process file lock around the whole read-merge-write
        sequence, and re-reads the CURRENT on-disk content fresh inside
        that lock (never a possibly-stale in-memory cache) — see this
        module's own header comment for the real data-loss bug this
        fixes, confirmed and reproduced this phase."""
        if len(normalized_records) != len(stable_keys):
            raise ValueError("normalized_records and stable_keys must be the same length")

        self._store_dir.mkdir(parents=True, exist_ok=True)
        lock = FileLock(str(self._lock_path), timeout=APPEND_LOCK_TIMEOUT_SECONDS)
        try:
            with lock:
                self._force_reload()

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
        except FileLockTimeout as e:
            raise TimeoutError(
                f"Could not acquire {self._lock_path} within {APPEND_LOCK_TIMEOUT_SECONDS}s — "
                "another process is likely mid-write. Never proceeded unprotected."
            ) from e

        return IngestionResult(
            entity_type=entity_type,
            records_fetched=len(normalized_records),
            records_added=added,
            duplicates_skipped=duplicates,
        )

    def remove_records(self, stable_keys: list[str]) -> int:
        """Removes exactly the given stable keys — used for quarantining
        records whose source company turned out to be unverifiable
        (MASTER TASK v3: the 2026-11-03 batch found to have been ingested
        from an unknown/unconfirmed company, moved to data/tally_quarantine/
        rather than deleted). Never used for ordinary ingestion — this
        store's normal contract is append-only; this is a deliberate,
        narrow exception for correcting a provenance problem, not a
        general-purpose delete.

        Same cross-process file lock + fresh-reread discipline as
        append_records() — removal races with a concurrent append the
        same way an append would race with another append. A key not
        present is silently skipped (not an error) so a caller can pass
        the exact set it wants gone without first re-checking what's
        still there. Returns how many keys were actually removed."""
        self._store_dir.mkdir(parents=True, exist_ok=True)
        lock = FileLock(str(self._lock_path), timeout=APPEND_LOCK_TIMEOUT_SECONDS)
        try:
            with lock:
                self._force_reload()
                removed = 0
                for key in stable_keys:
                    if key in self._records:
                        del self._records[key]
                        removed += 1
                self._persist()
        except FileLockTimeout as e:
            raise TimeoutError(
                f"Could not acquire {self._lock_path} within {APPEND_LOCK_TIMEOUT_SECONDS}s — "
                "another process is likely mid-write. Never proceeded unprotected."
            ) from e
        return removed

    def correct_canonical_customer_id(self, corrections: dict[str, str]) -> int:
        """Deliberate, narrow exception to this store's append-only
        contract — same posture as remove_records() above, added
        2026-12-04 (TASK BATCH item 1). Nulls out canonical_customer_id
        (and records an identity_excluded_reason) on voucher records that
        were already ingested BEFORE a bank/cash/internal ledger's real
        Tally group was covered by non_customer_ledgers.py, so an
        already-stored record stops misattributing a real transaction to
        a fabricated "customer". Every other field of the record is left
        untouched. Only ever called by a one-off, backed-up correction
        script — never by ordinary ingestion.

        `corrections`: {stable_record_key: reason}. A key not present, or
        whose canonical_customer_id is already None, is silently skipped.
        Returns how many records were actually corrected. Same
        cross-process file lock + fresh-reread discipline as
        append_records()/remove_records()."""
        self._store_dir.mkdir(parents=True, exist_ok=True)
        lock = FileLock(str(self._lock_path), timeout=APPEND_LOCK_TIMEOUT_SECONDS)
        try:
            with lock:
                self._force_reload()
                corrected = 0
                for key, reason in corrections.items():
                    record = self._records.get(key)
                    if record is None:
                        continue
                    data = record.get("data", {})
                    if data.get("canonical_customer_id") is None:
                        continue
                    data["canonical_customer_id"] = None
                    data["identity_excluded_reason"] = reason
                    corrected += 1
                self._persist()
        except FileLockTimeout as e:
            raise TimeoutError(
                f"Could not acquire {self._lock_path} within {APPEND_LOCK_TIMEOUT_SECONDS}s — "
                "another process is likely mid-write. Never proceeded unprotected."
            ) from e
        return corrected

    def set_canonical_customer_ids(self, assignments: dict[str, str | None]) -> int:
        """SETS canonical_customer_id on already-stored voucher records.

        The same deliberate, narrow exception to this store's append-only
        contract that remove_records() and correct_canonical_customer_id()
        above already are, and held to the same discipline: cross-process
        file lock, fresh re-read, every other field untouched, only ever
        called by a one-off backed-up migration script, never by ordinary
        ingestion.

        Added 2026-12-13 for the customer-identity mapping fix.
        correct_canonical_customer_id() above could only ever null an id
        out (it exists to UN-attribute bank/cash ledgers), and the fix
        needs the opposite: 557 sales vouchers whose party is a real
        customer were stored with None because the identity was parked in
        a review queue, and they need their real id written in.

        `assignments`: {stable_record_key: canonical_customer_id or None}.
        A key not present in the store is silently skipped; a record
        whose id already equals the assignment is skipped without being
        counted. Setting an id also clears any identity_excluded_reason
        left by a previous correction, so a record cannot claim both to
        have an identity and to have been excluded from having one.
        Returns how many records actually changed.
        """
        self._store_dir.mkdir(parents=True, exist_ok=True)
        lock = FileLock(str(self._lock_path), timeout=APPEND_LOCK_TIMEOUT_SECONDS)
        try:
            with lock:
                self._force_reload()
                changed = 0
                for key, canonical_id in assignments.items():
                    record = self._records.get(key)
                    if record is None:
                        continue
                    data = record.get("data", {})
                    if data.get("canonical_customer_id") == canonical_id:
                        continue
                    data["canonical_customer_id"] = canonical_id
                    if canonical_id is not None:
                        data.pop("identity_excluded_reason", None)
                    changed += 1
                self._persist()
        except FileLockTimeout as e:
            raise TimeoutError(
                f"Could not acquire {self._lock_path} within {APPEND_LOCK_TIMEOUT_SECONDS}s — "
                "another process is likely mid-write. Never proceeded unprotected."
            ) from e
        return changed

    def rekey_records(self, entity_types: tuple[str, ...], dry_run: bool = False) -> dict[str, Any]:
        """Re-files every record of `entity_types` under the stable key
        its CURRENT key definition produces. Same deliberate, narrow
        exception to the append-only contract as remove_records() and
        correct_canonical_customer_id() above — only ever called by a
        one-off, backed-up migration, never by ordinary ingestion.

        Needed when `keys.STABLE_FIELDS` gains a field for an entity type
        that already has stored records (2026-12-12: `source_company`
        added to the voucher types). Without a rekey, the next ingestion
        computes the NEW key, does not find it, and appends a SECOND
        record for every voucher already stored under its old key —
        doubling the entity.

        Nothing but the key changes: `data`, `ingested_at`, `source` and
        `schema_version` are carried over exactly, so no record's content
        or provenance is rewritten and nothing is double-counted.

        A record whose key is unchanged is left alone. Adding a field to
        a key only ever makes it MORE specific, so two distinct old keys
        cannot collide into one new key; a collision would therefore mean
        two records already held identical content, and the FIRST is kept
        with the collision counted and reported rather than silently
        overwritten.

        `dry_run=True` computes and reports the whole plan, writing
        nothing. Returns per-entity-type counts plus the totals."""
        from agent_core.tally_history.keys import compute_stable_key

        self._store_dir.mkdir(parents=True, exist_ok=True)
        lock = FileLock(str(self._lock_path), timeout=APPEND_LOCK_TIMEOUT_SECONDS)
        report: dict[str, Any] = {"by_entity_type": {}, "rekeyed": 0, "unchanged": 0, "collisions": 0, "dry_run": dry_run}
        try:
            with lock:
                self._force_reload()
                wanted = set(entity_types)
                # Snapshot the items first: the loop rewrites self._records.
                targets = [(k, r) for k, r in self._records.items() if r.get("entity_type") in wanted]
                for entity_type in sorted(wanted):
                    report["by_entity_type"][entity_type] = {"rekeyed": 0, "unchanged": 0, "collisions": 0, "total": 0}

                moves: list[tuple[str, str, dict[str, Any]]] = []
                for old_key, record in targets:
                    entity_type = record["entity_type"]
                    stats = report["by_entity_type"][entity_type]
                    stats["total"] += 1
                    new_key = compute_stable_key(entity_type, record.get("data") or {})
                    if new_key == old_key:
                        stats["unchanged"] += 1
                        report["unchanged"] += 1
                        continue
                    moves.append((old_key, new_key, record))

                claimed: set[str] = set()
                for old_key, new_key, record in moves:
                    entity_type = record["entity_type"]
                    stats = report["by_entity_type"][entity_type]
                    # Occupied by a record that is NOT one of the ones
                    # moving out, or already claimed by an earlier move.
                    occupied = new_key in claimed or (
                        new_key in self._records
                        and new_key not in {old for old, _new, _r in moves}
                    )
                    if occupied:
                        stats["collisions"] += 1
                        report["collisions"] += 1
                        continue
                    claimed.add(new_key)
                    stats["rekeyed"] += 1
                    report["rekeyed"] += 1
                    if dry_run:
                        continue
                    moved = dict(record)
                    moved["stable_record_key"] = new_key
                    del self._records[old_key]
                    self._records[new_key] = moved

                if not dry_run:
                    self._persist()
        except FileLockTimeout as e:
            raise TimeoutError(
                f"Could not acquire {self._lock_path} within {APPEND_LOCK_TIMEOUT_SECONDS}s — "
                "another process is likely mid-write. Never proceeded unprotected."
            ) from e
        return report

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

    def last_run_at_for(self, entity_type: str) -> str | None:
        """The most recent run_log timestamp for one entity_type — needed
        for snapshot/master-data types (e.g. stock_item_current) that have
        no per-record date of their own, so a caller otherwise has no way
        to say how current that snapshot is. None if this entity_type has
        never been run (or MAX_RUN_LOG_KEPT has already rotated its only
        run out — same honest-absence behavior as get_meta()'s own
        last_run_at, never a fabricated date)."""
        self._load()
        run_log = self._meta.get("run_log", [])
        for entry in reversed(run_log):
            if entry.get("entity_type") == entity_type:
                return entry.get("run_at")
        return None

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

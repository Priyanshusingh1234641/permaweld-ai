"""Which records a SNAPSHOT entity's last sync actually saw.

The historical store is append-only and deduplicating: `append_records()`
skips a record whose stable key is already stored, WITHOUT touching the
stored copy or its `ingested_at`. That is exactly right for a voucher
register, where a record once written never changes.

It is not enough for a SNAPSHOT entity — Bills Receivable, Bills Payable,
stock, ledger balances — where each sync fetches a complete current-state
report and the question a reader asks is "what is pending RIGHT NOW".
Three things go wrong without this module:

* A bill that has not changed is skipped on every later sync, so its
  `ingested_at` stays at the first run that saw it. "The latest run"
  therefore does NOT mean "everything currently pending".
* A bill that HAS changed (a part-payment) appends a second record, so
  the store holds two states of the same bill and summing both
  double-counts it.
* A bill that has been SETTLED simply stops appearing in Tally's report.
  Nothing in an append-only store ever marks it closed, so it lingers
  and keeps being counted forever.

Found the hard way on 2026-12-06: a first attempt at "outstanding comes
only from Tally" reduced the store to the latest `ingested_at` run, which
was exactly right for that day's data (the last run had added all 84
bills) and would have silently returned a handful of bills the first time
one of them was part-paid.

So each snapshot sync records a MANIFEST: the stable keys its fetch
actually returned, with when and from which company. Reading the current
position is then exact — the records named by the latest manifest, no
more and no less — while the append-only history underneath stays intact
and auditable.

Deliberately a separate, tiny JSON file rather than a new entity type in
the historical store itself: a manifest is metadata about a sync run, not
a business record, and mixing it in would make `list_all()`/`count()`
report numbers that are not business data.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "tally_history"
DEFAULT_STORE_FILE = "snapshot_manifests.json"

# Entity types whose sync is a full current-state snapshot. Only these
# get a manifest; a voucher register neither needs nor gets one.
#
# `stock_item_current` added 2026-12-13 — it had every property this
# module exists for and none of the protection. Keyed by `name` alone
# (keys.py's _MASTER_NAME_ONLY) and append-only, so when an item is
# RENAMED in Tally the new name lands as a new record and the old one
# lingers forever; `build_stock_summary_from_store()` summed both and
# counted the item twice.
#
# Found live: "JF5X-8-25MM  REPAIR KIT" was renamed to
# "JF5X-8-25MM  REPAIR KIT( Without Orifice)" in Tally between the
# 8-Dec and 13-Dec syncs. Both records carried 15 No's / Rs 69,830.42,
# so the app's TLV Traps total read Rs 30,55,596.79 against Tally's
# Rs 29,85,766.37 — over by exactly one copy, Rs 69,830.42, which is
# the stock variance the 7 PM report carried since 8-Dec.
#
# A rename is indistinguishable from "a new item plus a deleted one" in
# Tally's XML feed (no GUID is exposed — see keys.py), so no key change
# can fix this. A manifest can: it records which keys the fetch actually
# returned, so the renamed-away name simply stops being current.
SNAPSHOT_ENTITY_TYPES: tuple[str, ...] = (
    "outstanding", "payable", "stock", "ledger_outstanding", "stock_item_current",
)

# How many manifests to keep per (entity_type, company). Enough to see
# recent history and debug a bad sync, bounded so the file cannot grow
# without limit.
MAX_MANIFESTS_KEPT = 30


@dataclass(frozen=True)
class SnapshotManifest:
    entity_type: str
    source_company: str | None
    synced_at: str
    stable_keys: tuple[str, ...]
    record_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "entity_type": self.entity_type,
            "source_company": self.source_company,
            "synced_at": self.synced_at,
            "stable_keys": list(self.stable_keys),
            "record_count": self.record_count,
        }

    @staticmethod
    def from_dict(raw: dict[str, Any]) -> "SnapshotManifest":
        keys = tuple(raw.get("stable_keys") or ())
        return SnapshotManifest(
            entity_type=raw.get("entity_type", ""),
            source_company=raw.get("source_company"),
            synced_at=raw.get("synced_at", ""),
            stable_keys=keys,
            record_count=int(raw.get("record_count", len(keys))),
        )


class SnapshotManifestStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()

    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _read(self) -> list[dict[str, Any]]:
        path = self._path()
        if not path.exists():
            return []
        try:
            with path.open(encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, list) else []
        except Exception:  # noqa: BLE001 — a corrupt manifest file must degrade to "no manifest", never crash a sync
            return []

    def _write(self, entries: list[dict[str, Any]]) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        path = self._path()
        # Atomic replace — a half-written manifest would be worse than
        # none, since readers trust it to be the complete key set.
        fd, tmp = tempfile.mkstemp(dir=str(self._store_dir), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(entries, handle, indent=1)
            os.replace(tmp, path)
        except Exception:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def record(self, entity_type: str, source_company: str | None, stable_keys: list[str], synced_at: str | None = None) -> SnapshotManifest:
        """Records what this sync run actually saw. Called once per
        snapshot entity per run, AFTER the records themselves are stored
        — so a manifest never names a key that is not in the store."""
        manifest = SnapshotManifest(
            entity_type=entity_type,
            source_company=source_company,
            synced_at=synced_at or datetime.now(timezone.utc).isoformat(),
            stable_keys=tuple(stable_keys),
            record_count=len(stable_keys),
        )
        with self._lock:
            entries = self._read()
            entries.append(manifest.to_dict())
            kept: list[dict[str, Any]] = []
            seen: dict[tuple[str, str | None], int] = {}
            for entry in reversed(entries):
                key = (entry.get("entity_type", ""), entry.get("source_company"))
                seen[key] = seen.get(key, 0) + 1
                if seen[key] <= MAX_MANIFESTS_KEPT:
                    kept.append(entry)
            self._write(list(reversed(kept)))
        return manifest

    def latest(self, entity_type: str, source_company: str | None) -> SnapshotManifest | None:
        """The most recent manifest for this entity type AND company.
        Company-scoped deliberately: this business keeps one Tally
        company per financial year, and a later sync of LAST year's
        books must never be mistaken for the current position."""
        with self._lock:
            entries = self._read()
        matching = [
            e for e in entries
            if e.get("entity_type") == entity_type and e.get("source_company") == source_company
        ]
        if not matching:
            return None
        newest = max(matching, key=lambda e: e.get("synced_at") or "")
        return SnapshotManifest.from_dict(newest)

    def reset(self) -> None:
        """Test helper — never used by production code."""
        with self._lock:
            path = self._path()
            if path.exists():
                path.unlink()


_STORE: SnapshotManifestStore | None = None


def get_snapshot_manifest_store(store_dir: Path | str | None = None) -> SnapshotManifestStore:
    """`store_dir` keeps a manifest beside the historical store it
    describes. It matters for isolation, not convenience: every test that
    runs ingestion against an isolated TallyHistoricalStore(store_dir=tmp)
    would otherwise have its manifests written into the REAL
    data/tally_history/ directory — which is both a test polluting live
    data (CLAUDE.md's standing rule) and a source of order-dependent
    failures, caught exactly that way on 2026-12-06 when
    test_phase_v3_company_guard passed alone and failed in a full run.
    Callers that genuinely mean the real store pass nothing."""
    global _STORE
    if store_dir is not None:
        return SnapshotManifestStore(store_dir=store_dir)
    if _STORE is None:
        _STORE = SnapshotManifestStore()
    return _STORE


def reset_snapshot_manifest_store() -> None:
    global _STORE
    _STORE = None

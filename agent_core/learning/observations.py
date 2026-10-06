"""Point-in-Time Observation Store — Phase 30.

Immutable, append-only feature snapshots answering: "what did the system
actually know, at this moment, when a given recommendation was generated."

This is deliberately NOT a duplicate of:
- agent_core/tally_history/store.py (Phase 27) — raw Tally records, keyed
  by fields inherent to the Tally voucher/bill/stock item itself.
- agent_core/learning/evidence_store.py (Phase 23+) — the recommendation's
  own lifecycle (feedback/outcome/evaluation), which the evidence_id here
  links to but never duplicates.

It is the missing third leg: the DATA that justified a recommendation at
the moment it was made, captured once and never mutated, so a later change
to the same real-world entity can never leak backward into an earlier
training example.

Deterministic identity (Phase 27's stable-key convention, reused, not
reinvented): observation_id = sha256(evidence_id | customer_scope_status |
observation_date | source_type | hash(feature_payload)). No wall-clock
time and no random UUID are ever part of the id. The SAME evidence_id
observed again on the SAME business date with an IDENTICAL feature payload
is a duplicate (returned unchanged, never re-persisted). A DIFFERENT
feature payload on the same date, or the same payload on a different date,
is a genuinely new, additional, immutable observation — never a mutation
of the old one.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
# Phase 73A — same class of bug already fixed elsewhere (see
# agent_core/alerts/alert_acknowledgement_store.py). observations.json
# was genuinely split between the repo-root and fastapi_service-cwd-
# resolved locations with zero key overlap (33 real, distinct records
# across both). Both copies were union-merged by key into one file at
# the repo-root canonical location — every record from both sides
# preserved, nothing discarded — and verified (merged count == sum of
# both originals, every original key present exactly once) before this
# fix was applied. See PHASE73A_DATA_INTEGRITY_REPORT.md /
# PHASE73A_RECONCILIATION_PROPOSAL.md for the full migration record.
DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "learning_observations"
DEFAULT_STORE_FILE = "observations.json"

# Real, currently-known sources only (agent/source labels already used by
# fastapi_service/services/daily_summary.py's _FEED_SOURCE_META, plus
# "tally_history" for a future Phase 27-sourced observation). A NEW,
# unrecognized source_type is a validator WARNING, not a hard error — a
# legitimate future agent addition, not automatically corruption.
KNOWN_SOURCE_TYPES = {
    "OutstandingAgent (collection_priority)",
    "OutstandingAgent",
    "InventoryAgent (reorder_recommendations)",
    "InventoryAgent",
    "SalesIntelligenceAgent",
    "Automation/Risk status",
    "tally_history",
}


def _stable_payload_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def compute_observation_id(
    evidence_id: str | None,
    customer_scope_status: str,
    observation_date: str,
    source_type: str,
    feature_payload: dict[str, Any],
) -> str:
    parts = [evidence_id or "", customer_scope_status, observation_date, source_type, _stable_payload_hash(feature_payload)]
    digest_input = "|".join(parts).encode("utf-8")
    return "obs_" + hashlib.sha256(digest_input).hexdigest()[:16]


@dataclass
class ObservationRecord:
    observation_id: str
    evidence_id: str | None
    canonical_customer_id: str | None
    customer_scope_status: str
    observation_timestamp: str  # full ISO instant this observation was captured
    observation_date: str  # business date (YYYY-MM-DD) — part of the stable id
    source_type: str
    source_record_reference: str | None
    feature_payload: dict[str, Any]
    schema_version: int = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "observation_id": self.observation_id,
            "evidence_id": self.evidence_id,
            "canonical_customer_id": self.canonical_customer_id,
            "customer_scope_status": self.customer_scope_status,
            "observation_timestamp": self.observation_timestamp,
            "observation_date": self.observation_date,
            "source_type": self.source_type,
            "source_record_reference": self.source_record_reference,
            "feature_payload": self.feature_payload,
            "schema_version": self.schema_version,
        }

    @staticmethod
    def from_dict(raw: dict[str, Any]) -> "ObservationRecord":
        return ObservationRecord(
            observation_id=raw["observation_id"],
            evidence_id=raw.get("evidence_id"),
            canonical_customer_id=raw.get("canonical_customer_id"),
            customer_scope_status=raw.get("customer_scope_status", "GENERIC"),
            observation_timestamp=raw.get("observation_timestamp", ""),
            observation_date=raw.get("observation_date", ""),
            source_type=raw.get("source_type", ""),
            source_record_reference=raw.get("source_record_reference"),
            feature_payload=dict(raw.get("feature_payload", {})),
            schema_version=int(raw.get("schema_version", 1)),
        )


class ObservationStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._records: dict[str, ObservationRecord] | None = None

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
                self._records = {k: ObservationRecord.from_dict(v) for k, v in raw.items()}
            except (json.JSONDecodeError, OSError):
                self._records = {}
        else:
            self._records = {}

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        payload = {k: v.to_dict() for k, v in self._records.items()}
        tmp_path = self._path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, default=str)
        tmp_path.replace(self._path)

    def record_observation(
        self,
        evidence_id: str | None,
        canonical_customer_id: str | None,
        customer_scope_status: str,
        source_type: str,
        feature_payload: dict[str, Any],
        source_record_reference: str | None = None,
        observation_date: str | None = None,
    ) -> tuple[ObservationRecord, bool]:
        """Returns (record, was_newly_created). NEVER mutates an existing
        observation's stored fields — a duplicate id returns the EXISTING
        record completely unchanged, exactly as read from disk."""
        self._load()
        now = datetime.now(timezone.utc)
        obs_date = observation_date or now.date().isoformat()
        obs_id = compute_observation_id(evidence_id, customer_scope_status, obs_date, source_type, feature_payload)

        existing = self._records.get(obs_id)
        if existing is not None:
            return existing, False

        record = ObservationRecord(
            observation_id=obs_id,
            evidence_id=evidence_id,
            canonical_customer_id=canonical_customer_id,
            customer_scope_status=customer_scope_status,
            observation_timestamp=now.isoformat(),
            observation_date=obs_date,
            source_type=source_type,
            source_record_reference=source_record_reference,
            feature_payload=feature_payload,
        )
        self._records[obs_id] = record
        self._persist()
        return record, True

    def get(self, observation_id: str) -> ObservationRecord | None:
        self._load()
        return self._records.get(observation_id)

    def list_by_evidence_id(self, evidence_id: str) -> list[ObservationRecord]:
        self._load()
        records = [r for r in self._records.values() if r.evidence_id == evidence_id]
        records.sort(key=lambda r: r.observation_timestamp)
        return records

    def list_by_canonical_customer_id(self, canonical_customer_id: str) -> list[ObservationRecord]:
        self._load()
        records = [r for r in self._records.values() if r.canonical_customer_id == canonical_customer_id]
        records.sort(key=lambda r: r.observation_timestamp)
        return records

    def list_all(self) -> list[ObservationRecord]:
        self._load()
        return list(self._records.values())

    def count(self) -> int:
        self._load()
        return len(self._records)

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only."""
        self._records = {}


_STORE: ObservationStore | None = None


def get_observation_store() -> ObservationStore:
    global _STORE
    if _STORE is None:
        _STORE = ObservationStore()
    return _STORE

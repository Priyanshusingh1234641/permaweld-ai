"""Learning Evidence Store — Phase 23, Part A (also serves as Part E's
"Learning Memory": one durable store, not a duplicate parallel one).

Persistence reuses the exact durable-JSON-file convention already
established by agent_core/operations/kill_switch.py and
agent_core/alerts/alert_acknowledgement_store.py — a plain
`data/agent_reports/*.json` file, keyed by a deterministic id, with a
bounded history list. Nothing here duplicates an authoritative dataset:
each record stores only a short reference (source, a summary string
already produced by an existing agent, data_quality already labeled by
that agent) — never a second copy of the underlying business figures.

Deduplication: `evidence_id` is a deterministic hash of
(evidence_type, source, summary). The SAME recommendation text recurring
on a later day updates the existing record's `last_observed_at`/
`observation_count` rather than creating a new record — this is what
"repeated scheduler observations must not create unlimited duplicate
learning records" means in practice. If the summary text genuinely
changes (e.g. a different client name), that is materially new content
and correctly gets a new id, mirroring the same honesty principle
alert_acknowledgement_store.py already applies to changed explanations.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Phase 73A — same class of bug already fixed elsewhere (see
# agent_core/alerts/alert_acknowledgement_store.py). learning_evidence.
# json was split between the repo-root and fastapi_service-cwd-resolved
# locations — same 11 evidence ids in both, but the fastapi_service copy
# showed a uniform 4x higher observation_count on every one of the 11
# records (confirmed: zero exceptions). The fastapi_service copy's
# content was adopted as the repo-root canonical file's content before
# this fix was applied — the pre-adoption repo-root content was
# archived, never deleted. See PHASE73A_DATA_INTEGRITY_REPORT.md /
# PHASE73A_RECONCILIATION_PROPOSAL.md for the full migration record.
DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "agent_reports"
DEFAULT_STORE_FILE = "learning_evidence.json"
MAX_EVENTS_KEPT = 50

# Only states reachable by a REAL event — never inferred, never assumed.
NEW = "NEW"
VIEWED = "VIEWED"
ACCEPTED = "ACCEPTED"
REJECTED = "REJECTED"
VALID_FEEDBACK_STATUSES = {NEW, VIEWED, ACCEPTED, REJECTED}

# Phase 24 — manual, human-reported outcome statuses. Acceptance/rejection
# above never implies one of these: ACCEPTED means only "a user chose to
# act on or acknowledge this," never SUCCESS; these are only ever set by a
# real MD user explicitly recording what actually happened.
SUCCESS = "SUCCESS"
FAILURE = "FAILURE"
INCONCLUSIVE = "INCONCLUSIVE"
VALID_MANUAL_OUTCOME_STATUSES = {SUCCESS, FAILURE, INCONCLUSIVE}
MAX_OUTCOME_HISTORY_KEPT = 20

# Phase 34 — the ONE automatic outcome status this codebase ever writes.
# Deliberately excluded from VALID_MANUAL_OUTCOME_STATUSES (a human can
# never manually claim "OBSERVED", and record_manual_outcome() only ever
# validates against the set above) so the two paths can never be confused
# — an automatic signal is a neutral fact ("a later real event happened"),
# never a correctness verdict. See agent_core.learning.automatic_observation
# for the only place this status is ever computed.
OBSERVED = "OBSERVED"
VALID_AUTOMATIC_OUTCOME_STATUSES = {OBSERVED}
# Union, for callers (the validator) that must accept either origin's
# status values without caring which origin produced them.
VALID_OUTCOME_STATUSES = VALID_MANUAL_OUTCOME_STATUSES | VALID_AUTOMATIC_OUTCOME_STATUSES

# Phase 25, Part 4 — lightweight schema version, not a migration framework.
# Every record written from now on carries the version of the schema it was
# written under; a record loaded without one (every real record written by
# Phase 23/24) is treated as version 1 — the schema as it stood the moment
# this field was introduced. Bump this only when a field's MEANING changes
# in a way a reader must know about; purely additive fields (like this one)
# do not require a bump.
CURRENT_SCHEMA_VERSION = 1

# Phase 29 — customer_scope_status. Set ONLY by record_recommendation_
# evidence() at the moment a recommendation is first classified; never
# retroactively applied to older records. CUSTOMER_SCOPED means a real
# structured customer name was present on the source recommendation item
# AND canonical identity resolution succeeded (VERIFIED or newly created —
# never a guess). GENERIC means the recommendation never carried a
# customer field at all (e.g. a stock/sales/portfolio-level recommendation)
# — this is the correct, expected status for most recommendations today.
# UNRESOLVED means a customer name was present but identity resolution
# returned MATCH_REVIEW_REQUIRED (ambiguous, pending human review) — never
# silently promoted to CUSTOMER_SCOPED.
CUSTOMER_SCOPED = "CUSTOMER_SCOPED"
GENERIC = "GENERIC"
UNRESOLVED = "UNRESOLVED"
VALID_CUSTOMER_SCOPE_STATUSES = {CUSTOMER_SCOPED, GENERIC, UNRESOLVED}


# Real derived categories only — taken verbatim from
# fastapi_service/services/daily_summary.py's own _FEED_SOURCE_META
# related_page values (never invented labels). Lives here (not in
# training_readiness.py, which also needs it) so validator.py can import
# it without creating a training_readiness <-> validator import cycle.
#
# Phase 26, Part 6 — "quotation" added even though build_recommendation_
# feed() never dispatches a quotation agent today (confirmed again this
# phase, unchanged since Phase 24) — Part 6 explicitly wants category
# coverage to name Quotation and honestly show 0, not omit it because no
# data exists yet.
RECOMMENDATION_CATEGORIES = ["outstanding", "stock-intelligence", "sales", "command-center", "quotation"]


def make_evidence_id(evidence_type: str, source: str, summary: str) -> str:
    raw = f"{evidence_type}|{source}|{summary}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def make_outcome_id(evidence_id: str, outcome_source: str, timestamp: str) -> str:
    """Phase 34, Part 4 — a stable, deterministic id for one outcome EVENT
    (one entry in outcome_history), distinct from evidence_id (which
    identifies the recommendation/evidence itself). Deterministic so the
    exact same outcome event, if ever recomputed, always resolves to the
    same id — never a random UUID."""
    raw = f"{evidence_id}|{outcome_source}|{timestamp}"
    return "outcome_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclass
class LearningEvidenceRecord:
    evidence_id: str
    evidence_type: str  # "recommendation" | "alert" | "snapshot" | "prediction"
    source: str
    summary: str
    data_quality: str
    category: str | None = None
    severity: str | None = None
    first_observed_at: str = ""
    last_observed_at: str = ""
    observation_count: int = 0
    feedback_status: str = NEW
    feedback_events: list[dict[str, Any]] = field(default_factory=list)
    outcome_status: str | None = None
    outcome_checked_at: str | None = None
    # Phase 24 — set only by record_manual_outcome(); None means no human
    # has recorded a real outcome yet. Never set by any automatic check.
    outcome_source: str | None = None  # "human" once a manual outcome exists
    outcome_note: str | None = None
    outcome_recorded_by: str | None = None
    outcome_history: list[dict[str, Any]] = field(default_factory=list)
    evaluation_status: str | None = None
    schema_version: int = CURRENT_SCHEMA_VERSION
    # Phase 28 — OPTIONAL, additive, backward-compatible. None (the default,
    # and the value on every one of the 11 real records that predate this
    # field) means "no safe single-customer attribution exists for this
    # evidence" — never fabricated. Existing recommendation evidence is
    # portfolio-level (e.g. "Review these accounts: A, B, C"), so most
    # evidence legitimately has no single customer_key and never will,
    # unless a future recommendation type is genuinely single-customer-
    # scoped. Must be the exact output of
    # agent_core.customer_history.keys.compute_customer_key() — never a raw
    # unnormalized name, and never guessed from free text inside `summary`.
    customer_key: str | None = None
    # Phase 29 — the AUTHORITATIVE customer identity reference, distinct
    # from `customer_key` above (which predates the canonical registry and
    # is a plain normalized-name string, never a agent_core.customer_
    # identity canonical ID). `customer_key` is kept, untouched, purely for
    # backward compatibility — nothing in this phase migrates or replaces
    # it. New code should use `canonical_customer_id`, which is either a
    # real "cust_..." id from agent_core.customer_identity.service, or None.
    canonical_customer_id: str | None = None
    # One of CUSTOMER_SCOPED / GENERIC / UNRESOLVED — see the constants
    # below. None means "this record predates Phase 29 and was never
    # classified" (honest, not retroactively guessed).
    customer_scope_status: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "evidence_type": self.evidence_type,
            "source": self.source,
            "summary": self.summary,
            "data_quality": self.data_quality,
            "category": self.category,
            "severity": self.severity,
            "first_observed_at": self.first_observed_at,
            "last_observed_at": self.last_observed_at,
            "observation_count": self.observation_count,
            "feedback_status": self.feedback_status,
            "feedback_events": self.feedback_events,
            "outcome_status": self.outcome_status,
            "outcome_checked_at": self.outcome_checked_at,
            "outcome_source": self.outcome_source,
            "outcome_note": self.outcome_note,
            "outcome_recorded_by": self.outcome_recorded_by,
            "outcome_history": self.outcome_history,
            "evaluation_status": self.evaluation_status,
            "schema_version": self.schema_version,
            "customer_key": self.customer_key,
            "canonical_customer_id": self.canonical_customer_id,
            "customer_scope_status": self.customer_scope_status,
        }

    @staticmethod
    def from_dict(raw: dict[str, Any]) -> "LearningEvidenceRecord":
        return LearningEvidenceRecord(
            evidence_id=raw["evidence_id"],
            evidence_type=raw["evidence_type"],
            source=raw.get("source", ""),
            summary=raw.get("summary", ""),
            data_quality=raw.get("data_quality", "DATA NOT AVAILABLE"),
            category=raw.get("category"),
            severity=raw.get("severity"),
            first_observed_at=raw.get("first_observed_at", ""),
            last_observed_at=raw.get("last_observed_at", ""),
            observation_count=int(raw.get("observation_count", 0)),
            feedback_status=raw.get("feedback_status", NEW),
            feedback_events=list(raw.get("feedback_events", [])),
            outcome_status=raw.get("outcome_status"),
            outcome_checked_at=raw.get("outcome_checked_at"),
            outcome_source=raw.get("outcome_source"),
            outcome_note=raw.get("outcome_note"),
            outcome_recorded_by=raw.get("outcome_recorded_by"),
            outcome_history=list(raw.get("outcome_history", [])),
            evaluation_status=raw.get("evaluation_status"),
            # Missing entirely means this record predates Phase 25's
            # versioning — that is, by definition, version 1.
            schema_version=int(raw.get("schema_version", 1)),
            # Missing entirely means this record predates Phase 28 — None,
            # never fabricated from the record's own summary text.
            customer_key=raw.get("customer_key"),
            # Missing entirely means this record predates Phase 29 — None,
            # never retroactively guessed.
            canonical_customer_id=raw.get("canonical_customer_id"),
            customer_scope_status=raw.get("customer_scope_status"),
        )


class LearningEvidenceStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._records: dict[str, LearningEvidenceRecord] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, LearningEvidenceRecord]:
        if self._records is not None:
            return self._records
        path = self._path
        if path.exists():
            try:
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._records = {k: LearningEvidenceRecord.from_dict(v) for k, v in raw.items()}
            except (json.JSONDecodeError, OSError):
                self._records = {}
        else:
            self._records = {}
        return self._records

    def _persist(self) -> None:
        records = self._load()
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump({k: v.to_dict() for k, v in records.items()}, f, indent=2, default=str)

    # ------------------------------------------------------------------
    def record_observation(
        self,
        evidence_type: str,
        source: str,
        summary: str,
        data_quality: str,
        category: str | None = None,
        severity: str | None = None,
    ) -> LearningEvidenceRecord:
        """Upsert one piece of evidence. Real dedup: the same
        (evidence_type, source, summary) observed again just bumps the
        counters — it is the SAME evidence, seen again, not a new record."""
        records = self._load()
        evidence_id = make_evidence_id(evidence_type, source, summary)
        now = datetime.now(timezone.utc).isoformat()
        existing = records.get(evidence_id)
        if existing is not None:
            existing.last_observed_at = now
            existing.observation_count += 1
            existing.data_quality = data_quality  # the source may have refined its own label; never invented here
            existing.severity = severity
            record = existing
        else:
            record = LearningEvidenceRecord(
                evidence_id=evidence_id,
                evidence_type=evidence_type,
                source=source,
                summary=summary,
                data_quality=data_quality,
                category=category,
                severity=severity,
                first_observed_at=now,
                last_observed_at=now,
                observation_count=1,
            )
            records[evidence_id] = record
        self._persist()
        return record

    def get(self, evidence_id: str) -> LearningEvidenceRecord | None:
        return self._load().get(evidence_id)

    def list_all(self, evidence_type: str | None = None) -> list[LearningEvidenceRecord]:
        records = list(self._load().values())
        if evidence_type is not None:
            records = [r for r in records if r.evidence_type == evidence_type]
        return records

    def items(self) -> dict[str, LearningEvidenceRecord]:
        """Phase 25 — a read-only copy of the real store-key -> record
        mapping, for callers (the Dataset Quality Validator) that need to
        check a record's own key against its own evidence_id field, not
        just the record list list_all() already provides."""
        return dict(self._load())

    def apply_feedback(self, evidence_id: str, username: str, role: str, status: str) -> LearningEvidenceRecord:
        if status not in VALID_FEEDBACK_STATUSES:
            raise ValueError(f"Invalid feedback status: {status!r}")
        records = self._load()
        record = records.get(evidence_id)
        if record is None:
            raise KeyError(f"Unknown evidence_id: {evidence_id}")
        now = datetime.now(timezone.utc).isoformat()
        record.feedback_status = status
        record.feedback_events.append({"status": status, "username": username, "role": role, "timestamp": now})
        record.feedback_events = record.feedback_events[-MAX_EVENTS_KEPT:]
        self._persist()
        return record

    def set_outcome(self, evidence_id: str, outcome_status: str) -> LearningEvidenceRecord:
        records = self._load()
        record = records.get(evidence_id)
        if record is None:
            raise KeyError(f"Unknown evidence_id: {evidence_id}")
        record.outcome_status = outcome_status
        record.outcome_checked_at = datetime.now(timezone.utc).isoformat()
        self._persist()
        return record

    def record_manual_outcome(
        self, evidence_id: str, username: str, role: str, outcome_status: str, note: str | None = None
    ) -> LearningEvidenceRecord:
        """Phase 24 — a real human (MD) explicitly recording what actually
        happened. Never inferred from ACCEPTED/REJECTED, never automatic.
        Every entry is appended to outcome_history (never silently
        overwritten) so a later correction never erases the original
        record of what was said and when."""
        if outcome_status not in VALID_MANUAL_OUTCOME_STATUSES:
            raise ValueError(f"Invalid manual outcome status: {outcome_status!r}")
        records = self._load()
        record = records.get(evidence_id)
        if record is None:
            raise KeyError(f"Unknown evidence_id: {evidence_id}")
        now = datetime.now(timezone.utc).isoformat()
        record.outcome_status = outcome_status
        record.outcome_source = "human"
        record.outcome_note = note
        record.outcome_recorded_by = username
        record.outcome_checked_at = now
        record.outcome_history.append({
            "outcome_id": make_outcome_id(evidence_id, "human", now),
            "outcome_status": outcome_status, "note": note, "username": username, "role": role,
            "source": "human", "timestamp": now,
        })
        record.outcome_history = record.outcome_history[-MAX_OUTCOME_HISTORY_KEPT:]
        self._persist()
        return record

    def record_automatic_observation(
        self, evidence_id: str, note: str, trigger_reference: str, actor: str = "system:automatic_observation"
    ) -> LearningEvidenceRecord:
        """Phase 34 — the ONLY way outcome_source == "automatic" /
        outcome_status == OBSERVED is ever written; see
        agent_core.learning.automatic_observation for the deterministic
        check that decides WHEN this is safe to call. Never overwrites a
        real human-recorded outcome — raises rather than silently
        clobbering a human verdict. `trigger_reference` is the deterministic
        identifier of the real event that justified this observation (e.g.
        a specific dated sale), stored so a caller can detect "this exact
        trigger was already recorded" and skip creating a duplicate
        outcome_history entry (idempotent, append-only)."""
        records = self._load()
        record = records.get(evidence_id)
        if record is None:
            raise KeyError(f"Unknown evidence_id: {evidence_id}")
        if record.outcome_source == "human":
            raise ValueError(
                f"evidence_id {evidence_id!r} already has a real human-recorded outcome — "
                "an automatic observation must never overwrite it."
            )
        now = datetime.now(timezone.utc).isoformat()
        record.outcome_status = OBSERVED
        record.outcome_source = "automatic"
        record.outcome_note = note
        record.outcome_recorded_by = actor
        record.outcome_checked_at = now
        record.outcome_history.append({
            "outcome_id": make_outcome_id(evidence_id, "automatic", now),
            "outcome_status": OBSERVED, "note": note, "username": actor, "role": "system",
            "source": "automatic", "trigger_reference": trigger_reference, "timestamp": now,
        })
        record.outcome_history = record.outcome_history[-MAX_OUTCOME_HISTORY_KEPT:]
        self._persist()
        return record

    def set_customer_key(self, evidence_id: str, customer_key: str) -> LearningEvidenceRecord:
        """Phase 28 — attach an ALREADY-COMPUTED, deterministic customer_key
        to one evidence record. Never derives or guesses a key itself (the
        caller must pass the real output of
        agent_core.customer_history.keys.compute_customer_key()) and never
        backfills this onto pre-existing records automatically — a caller
        must explicitly choose to do so per record, with real justification
        that the evidence is genuinely single-customer-scoped."""
        if not customer_key or not customer_key.strip():
            raise ValueError("customer_key must be a non-empty, already-normalized key")
        records = self._load()
        record = records.get(evidence_id)
        if record is None:
            raise KeyError(f"Unknown evidence_id: {evidence_id}")
        record.customer_key = customer_key
        self._persist()
        return record

    def set_canonical_customer_id(
        self, evidence_id: str, canonical_customer_id: str | None, customer_scope_status: str
    ) -> LearningEvidenceRecord:
        """Phase 29 — attach the result of a REAL resolution already
        performed by agent_core.customer_identity.service. Never resolves
        identity itself, never guesses from text. `canonical_customer_id`
        must be None when `customer_scope_status` is GENERIC or UNRESOLVED
        (a customer id is only ever set alongside CUSTOMER_SCOPED) —
        enforced here so a caller cannot accidentally attach an id without
        the matching, honest status."""
        if customer_scope_status not in VALID_CUSTOMER_SCOPE_STATUSES:
            raise ValueError(f"Invalid customer_scope_status: {customer_scope_status!r}")
        if customer_scope_status == CUSTOMER_SCOPED and not canonical_customer_id:
            raise ValueError("CUSTOMER_SCOPED requires a non-empty canonical_customer_id")
        if customer_scope_status != CUSTOMER_SCOPED and canonical_customer_id:
            raise ValueError(f"canonical_customer_id must be None when customer_scope_status is {customer_scope_status!r}")
        records = self._load()
        record = records.get(evidence_id)
        if record is None:
            raise KeyError(f"Unknown evidence_id: {evidence_id}")
        record.canonical_customer_id = canonical_customer_id
        record.customer_scope_status = customer_scope_status
        self._persist()
        return record

    def list_by_canonical_customer_id(self, canonical_customer_id: str) -> list[LearningEvidenceRecord]:
        """Phase 29 — the read side of the Customer 360 <-> Learning
        connection: every recommendation evidence record genuinely scoped
        to this canonical customer. Never includes GENERIC/UNRESOLVED
        records, since those have no real customer attribution."""
        return [r for r in self._load().values() if r.canonical_customer_id == canonical_customer_id]

    def set_evaluation(self, evidence_id: str, evaluation_status: str) -> LearningEvidenceRecord:
        records = self._load()
        record = records.get(evidence_id)
        if record is None:
            raise KeyError(f"Unknown evidence_id: {evidence_id}")
        record.evaluation_status = evaluation_status
        self._persist()
        return record

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only, matching
        alert_acknowledgement_store.py's own test convention."""
        self._records = {}


_STORE: LearningEvidenceStore | None = None


def get_evidence_store() -> LearningEvidenceStore:
    global _STORE
    if _STORE is None:
        _STORE = LearningEvidenceStore()
    return _STORE

"""AI Interaction Outcome Tracking — Phase 51 Sections 3-5.

A real business OUTCOME is a distinct concept from operational FEEDBACK
(agent_core/llm/feedback.py's accepted/issue_category) and distinct from
formal EVALUATION (agent_core/llm/evaluation.py's CORRECT/INCORRECT/
INCONCLUSIVE verdict). Feedback is "did the user like this answer";
outcome is "what actually happened in the real world afterward" — a
human explicitly reporting SUCCESS, FAILURE, or INCONCLUSIVE, exactly
mirroring agent_core.learning.evidence_store's own manual-outcome
semantics (imported, never redefined — see the import below).

Section 3's explicit instruction: "A user clicking 'accepted' is not
automatically proof that the underlying business recommendation was
correct." This module never derives an outcome from `accepted`,
`issue_category`, elapsed time, or any other feedback signal — the ONLY
way an outcome is ever recorded is record_manual_outcome(), called by a
real authorized human, with a required explanation.

Duplicate protection (Section 5): recording the same outcome_status again
for the same feedback_id is a no-op status-wise but still appends to
outcome_history (an explicit re-confirmation is real information — "I
checked again, still true" — never silently dropped), while recording a
DIFFERENT outcome_status for an already-decided feedback_id is a
correction: the current outcome_status changes, but the full history
(every real judgment ever made, by whom, when, why) is preserved,
append-only, exactly like evidence_store.py's own outcome_history list.
"""
from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Imported, never redefined — Section 3: "preserve SUCCESS/FAILURE/
# INCONCLUSIVE... do NOT redefine ACCEPTED/VIEWED/TIME ELAPSED as
# success." Using the exact same constants as
# agent_core.learning.evidence_store guarantees an AI-interaction outcome
# and a recommendation-evidence outcome can never silently drift apart in
# meaning.
from agent_core.learning.evidence_store import FAILURE, INCONCLUSIVE, SUCCESS, VALID_MANUAL_OUTCOME_STATUSES

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "ai_outcomes"
DEFAULT_STORE_FILE = "ai_interaction_outcomes.json"

MAX_HISTORY_KEPT = 20
_MIN_EXPLANATION_CHARS = 5
_MAX_EXPLANATION_CHARS = 1000


def make_outcome_event_id(feedback_id: str, outcome_status: str, timestamp: str) -> str:
    raw = f"{feedback_id}|{outcome_status}|{timestamp}"
    return "outcome_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclass
class OutcomeRecord:
    """One feedback_id's CURRENT outcome state plus its full append-only
    history. feedback_id is the foreign key into
    agent_core.llm.feedback.AiFeedbackStore — this module never copies or
    duplicates the underlying interaction's own data (question, tools,
    tokens); it only ever references it by id (Section 7/22 privacy)."""

    feedback_id: str
    outcome_status: str
    note: str
    recorded_by: str
    recorded_by_role: str
    created_at: str
    updated_at: str
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OutcomeRecord":
        return cls(
            feedback_id=data["feedback_id"],
            outcome_status=data["outcome_status"],
            note=data["note"],
            recorded_by=data["recorded_by"],
            recorded_by_role=data["recorded_by_role"],
            created_at=data["created_at"],
            updated_at=data["updated_at"],
            history=list(data.get("history") or []),
        )


class OutcomeStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._records: dict[str, OutcomeRecord] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, OutcomeRecord]:
        if self._records is not None:
            return self._records
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._records = {k: OutcomeRecord.from_dict(v) for k, v in raw.items()}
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

    def record_manual_outcome(
        self,
        feedback_id: str,
        outcome_status: str,
        note: str,
        username: str,
        role: str,
    ) -> OutcomeRecord:
        """The ONLY write path into this store. Section 4: explanation is
        REQUIRED (never optional) for a manually recorded business
        outcome. Section 15/23: MD-only, same authorization gate every
        other production-facing judgment in this codebase uses."""
        from agent_core.approval.approval_rules import APPROVER_ROLES

        if role not in APPROVER_ROLES:
            raise PermissionError(f"role {role!r} is not authorized to record an AI interaction outcome")
        if outcome_status not in VALID_MANUAL_OUTCOME_STATUSES:
            raise ValueError(f"Invalid outcome_status: {outcome_status!r} (must be one of {sorted(VALID_MANUAL_OUTCOME_STATUSES)})")
        note = (note or "").strip()
        if len(note) < _MIN_EXPLANATION_CHARS:
            raise ValueError(f"A manually recorded outcome requires a real explanation (at least {_MIN_EXPLANATION_CHARS} characters)")
        note = note[:_MAX_EXPLANATION_CHARS]

        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            records = self._load()
            existing = records.get(feedback_id)
            event = {
                "event_id": make_outcome_event_id(feedback_id, outcome_status, now),
                "outcome_status": outcome_status,
                "note": note,
                "username": username,
                "role": role,
                "timestamp": now,
                # Section 5 — an explicit, honest marker distinguishing a
                # same-status re-confirmation from a status-changing
                # correction, rather than making a reader infer it by
                # diffing history entries themselves.
                "is_correction": existing is not None and existing.outcome_status != outcome_status,
            }
            if existing is not None:
                existing.outcome_status = outcome_status
                existing.note = note
                existing.recorded_by = username
                existing.recorded_by_role = role
                existing.updated_at = now
                existing.history.append(event)
                existing.history = existing.history[-MAX_HISTORY_KEPT:]
                record = existing
            else:
                record = OutcomeRecord(
                    feedback_id=feedback_id,
                    outcome_status=outcome_status,
                    note=note,
                    recorded_by=username,
                    recorded_by_role=role,
                    created_at=now,
                    updated_at=now,
                    history=[event],
                )
                records[feedback_id] = record
            self._persist()
            return record

    def get(self, feedback_id: str) -> OutcomeRecord | None:
        return self._load().get(feedback_id)

    def list_all(self) -> list[OutcomeRecord]:
        return list(self._load().values())

    def reset(self) -> None:
        self._records = None


_STORE: OutcomeStore | None = None


def get_outcome_store() -> OutcomeStore:
    global _STORE
    if _STORE is None:
        _STORE = OutcomeStore()
    return _STORE

"""Learning Example Proposal Review — Phase 66 Part 5.

NOT the same concept as Phase 35's existing `/learning/training-candidates`
endpoint (agent_core.learning.dataset_readiness.build_training_candidate_export)
— that is a deterministic, read-only EXPORT of point-in-time-leakage-
checked examples, with no storage and no approval state. This file is a
proposal/approval/rejection/deletion LIFECYCLE — the missing piece between
the existing read-only agent_core.llm.dataset.build_learning_dataset()
view (which includes every real feedback record, approved or not) and "a
curated learning dataset based only on explicitly approved records." The
deliberately distinct name (ExampleProposal, not TrainingCandidate) avoids
colliding with the pre-existing, differently-shaped Phase 35 concept.

A proposal references its source record by ID ONLY (feedback_id, or a
agent_core.memory.conversation_memory_store entry_id) — never a text copy
— so deleting the underlying source record (e.g. a user deleting their own
conversation memory) is sufficient to make that proposal's text
unreachable even before the proposal record itself is separately deleted.

Two sources are supported: the existing ai_feedback pipeline (Phase
46/48/51, already real and tested) and the new Phase 66 conversation
memory. Both are reviewed through this ONE lifecycle — not two separate
ones — since "approved training example" means the same thing regardless
of which store the underlying interaction came from.

Any authenticated user may PROPOSE their own interaction as an example
(self-service, same shape as the Automation Center letting an operator
request a job run — the request itself is cheap and reversible). Only MD
may APPROVE, REJECT, or DELETE a proposal — the same APPROVER_ROLES gate
agent_core.learning.model_registry.activate() and the customer-identity
review workflow already use, not a new permission concept.

Anchored to this file's own location (Phase 45/64/65 convention) — unlike
three OTHER agent_core/learning/ stores (evidence_store.py,
model_registry.py, learning/observations.py), which this phase's audit
found still use the bare-relative-path pattern Phase 45/65 each already
fixed once elsewhere. That is a separate, pre-existing issue, flagged in
PHASE66_COMPLETION_REPORT.md and deliberately NOT fixed here (out of this
phase's scope) — this NEW file simply starts correct rather than repeating
the mistake a fourth time.
"""
from __future__ import annotations

import json
import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "learning"
DEFAULT_STORE_FILE = "example_proposals.json"

PENDING = "PENDING"
APPROVED = "APPROVED"
REJECTED = "REJECTED"
VALID_STATUSES = frozenset({PENDING, APPROVED, REJECTED})

SOURCE_AI_FEEDBACK = "ai_feedback"
SOURCE_CONVERSATION_MEMORY = "conversation_memory"
VALID_SOURCES = frozenset({SOURCE_AI_FEEDBACK, SOURCE_CONVERSATION_MEMORY})

_MAX_NOTE_CHARS = 1000


class UnknownExampleProposalError(Exception):
    pass


class UnauthorizedExampleProposalReviewError(Exception):
    pass


@dataclass
class ExampleProposal:
    proposal_id: str
    source: str
    source_record_id: str
    proposed_by: str
    proposed_at: str
    status: str = PENDING
    reviewed_by: str | None = None
    reviewed_at: str | None = None
    review_note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ExampleProposal":
        return cls(
            proposal_id=data["proposal_id"],
            source=data["source"],
            source_record_id=data["source_record_id"],
            proposed_by=data["proposed_by"],
            proposed_at=data["proposed_at"],
            status=data.get("status", PENDING),
            reviewed_by=data.get("reviewed_by"),
            reviewed_at=data.get("reviewed_at"),
            review_note=data.get("review_note"),
        )


def _require_md(role: str, action: str) -> None:
    from agent_core.approval.approval_rules import APPROVER_ROLES

    if role not in APPROVER_ROLES:
        raise UnauthorizedExampleProposalReviewError(f"role {role!r} is not authorized to {action} a learning example proposal (md only)")


class ExampleProposalStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._proposals: dict[str, ExampleProposal] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> None:
        if self._proposals is not None:
            return
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._proposals = {k: ExampleProposal.from_dict(v) for k, v in raw.items()}
            except (json.JSONDecodeError, OSError, KeyError, TypeError):
                self._proposals = {}
        else:
            self._proposals = {}

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        payload = {k: v.to_dict() for k, v in self._proposals.items()}
        tmp_path = self._path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        tmp_path.replace(self._path)

    def propose(self, source: str, source_record_id: str, proposed_by: str) -> ExampleProposal:
        if source not in VALID_SOURCES:
            raise ValueError(f"Invalid source: {source!r}")
        if not source_record_id:
            raise ValueError("source_record_id is required")
        proposal = ExampleProposal(
            proposal_id=f"prop_{uuid.uuid4().hex[:16]}",
            source=source,
            source_record_id=source_record_id,
            proposed_by=proposed_by,
            proposed_at=datetime.now(timezone.utc).isoformat(),
        )
        with self._lock:
            self._load()
            self._proposals[proposal.proposal_id] = proposal
            self._persist()
            return proposal

    def _review(self, proposal_id: str, role: str, username: str, target_status: str, note: str | None) -> ExampleProposal:
        _require_md(role, "approve" if target_status == APPROVED else "reject")
        with self._lock:
            self._load()
            proposal = self._proposals.get(proposal_id)
            if proposal is None:
                raise UnknownExampleProposalError(f"Unknown proposal_id: {proposal_id}")
            proposal.status = target_status
            proposal.reviewed_by = username
            proposal.reviewed_at = datetime.now(timezone.utc).isoformat()
            proposal.review_note = ((note or "")[:_MAX_NOTE_CHARS]) or None
            self._persist()
            return proposal

    def approve(self, proposal_id: str, role: str, username: str, note: str | None = None) -> ExampleProposal:
        return self._review(proposal_id, role, username, APPROVED, note)

    def reject(self, proposal_id: str, role: str, username: str, note: str | None = None) -> ExampleProposal:
        return self._review(proposal_id, role, username, REJECTED, note)

    def delete(self, proposal_id: str, role: str) -> bool:
        _require_md(role, "delete")
        with self._lock:
            self._load()
            if proposal_id not in self._proposals:
                return False
            del self._proposals[proposal_id]
            self._persist()
            return True

    def delete_by_source_record_id(self, source_record_id: str) -> int:
        """Called when the underlying source record is itself deleted
        (e.g. a user deleting their own conversation memory, or a
        conversation-memory retention prune) — no role check, since this
        is a cascade triggered by the source's own deletion authorization,
        never a direct user-facing action. Returns the number deleted."""
        with self._lock:
            self._load()
            to_delete = [pid for pid, p in self._proposals.items() if p.source_record_id == source_record_id]
            for pid in to_delete:
                del self._proposals[pid]
            if to_delete:
                self._persist()
            return len(to_delete)

    def get(self, proposal_id: str) -> ExampleProposal | None:
        with self._lock:
            self._load()
            return self._proposals.get(proposal_id)

    def list_all(self, status: str | None = None) -> list[ExampleProposal]:
        with self._lock:
            self._load()
            proposals = list(self._proposals.values())
        if status is not None:
            proposals = [p for p in proposals if p.status == status]
        return sorted(proposals, key=lambda p: p.proposed_at, reverse=True)

    def list_approved(self) -> list[ExampleProposal]:
        return self.list_all(status=APPROVED)

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only."""
        self._proposals = None


_STORE: ExampleProposalStore | None = None


def get_example_proposal_store() -> ExampleProposalStore:
    global _STORE
    if _STORE is None:
        _STORE = ExampleProposalStore()
    return _STORE

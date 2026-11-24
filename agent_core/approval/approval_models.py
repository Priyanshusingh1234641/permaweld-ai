"""Approval state machine data models — Phase 6 Part 2 / Part 5.

`ApprovalState` — 7 states, all genuinely used (none added speculatively):
    PENDING       created from an ApprovalCandidate, awaiting any human attention
    UNDER_REVIEW  a reviewer has started looking at it (optional step — a
                  reviewer may also approve/reject directly from PENDING;
                  see approval_rules.VALID_TRANSITIONS)
    APPROVED      a human explicitly approved it — required before execution
    REJECTED      a human explicitly rejected it — terminal
    EXPIRED       its validity window (agent_core/config/approval_policy.py)
                  elapsed before a decision or before execution — terminal
    EXECUTED      the approved safe action ran successfully — terminal
    FAILED        execution was attempted and raised — see approval_rules
                  for the one allowed retry transition (FAILED -> EXECUTED)

`ApprovalContext` is a frozen (immutable) snapshot of exactly the fields
Part 5 requires, captured once at creation time from the source
`ApprovalCandidate` plus the workflow's `data_quality`. Nothing in this
module — or anywhere else, since the dataclass is frozen — can silently
change it after creation. If the underlying recommendation changes
materially, `ApprovalEngine.create()` raises rather than mutating the
existing context — see approval_engine.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from agent_core.approvals.approval_candidate import ApprovalCandidate
from agent_core.approvals.approval_types import RiskCategory


class ApprovalState(str, Enum):
    PENDING = "pending"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    EXECUTED = "executed"
    FAILED = "failed"


TERMINAL_STATES = frozenset({ApprovalState.REJECTED, ApprovalState.EXPIRED, ApprovalState.EXECUTED})


@dataclass(frozen=True)
class ApprovalContext:
    """Immutable — see module docstring. Every field here is copied by value
    (str/float/tuple/datetime), not by reference to anything mutable, so
    holding an ApprovalContext can never observe a later change elsewhere."""

    candidate_id: str
    event_id: str
    recommended_action: str
    reason: str
    risk_level: RiskCategory
    supporting_agents: tuple[str, ...]
    data_quality: str | None
    captured_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "event_id": self.event_id,
            "recommended_action": self.recommended_action,
            "reason": self.reason,
            "risk_level": self.risk_level.value,
            "supporting_agents": list(self.supporting_agents),
            "data_quality": self.data_quality,
            "captured_at": self.captured_at.isoformat(),
        }

    @staticmethod
    def from_candidate(candidate: ApprovalCandidate, data_quality: str | None) -> "ApprovalContext":
        return ApprovalContext(
            candidate_id=candidate.candidate_id,
            event_id=candidate.event_id,
            recommended_action=candidate.recommended_action,
            reason=candidate.reason,
            risk_level=candidate.risk_level,
            supporting_agents=tuple(candidate.supporting_agents),
            data_quality=data_quality,
            captured_at=candidate.created_at,
        )

    @staticmethod
    def from_dict(raw: dict[str, Any]) -> "ApprovalContext":
        """Phase 39 — reconstructs a real, previously-persisted context.
        Additive only: every field below already existed in to_dict()'s
        output; nothing new is invented here."""
        return ApprovalContext(
            candidate_id=raw["candidate_id"],
            event_id=raw["event_id"],
            recommended_action=raw["recommended_action"],
            reason=raw["reason"],
            risk_level=RiskCategory(raw["risk_level"]),
            supporting_agents=tuple(raw.get("supporting_agents", [])),
            data_quality=raw.get("data_quality"),
            captured_at=datetime.fromisoformat(raw["captured_at"]),
        )


@dataclass
class ApprovalRecord:
    """The mutable half — everything ApprovalContext is not. approval_id is
    deliberately the same value as the source candidate_id: Part 5 requires
    a materially-changed recommendation to become a *new* ApprovalCandidate
    (and therefore a new ApprovalRecord) rather than mutating this one, so a
    1:1 candidate:record relationship holds for the life of this engine and
    a second id would carry no information the first doesn't already have.
    """

    context: ApprovalContext
    state: ApprovalState = ApprovalState.PENDING
    approval_id: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime | None = None
    reviewer: str | None = None
    reviewer_role: str | None = None
    # Multi-person accounts — the real person behind `reviewer` (a shared
    # login like "md" can be several people). Additive/optional, same
    # backward-compat guarantee as every other field here.
    reviewer_name: str | None = None
    decision_reason: str | None = None
    decided_at: datetime | None = None
    executed_action_type: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.approval_id:
            self.approval_id = self.context.candidate_id

    def record_event(self, event: str, **details: Any) -> None:
        entry = {
            "event": event,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "state": self.state.value,
        }
        entry.update(details)
        self.history.append(entry)

    def to_dict(self) -> dict[str, Any]:
        return {
            "approval_id": self.approval_id,
            "context": self.context.to_dict(),
            "state": self.state.value,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "reviewer": self.reviewer,
            "reviewer_role": self.reviewer_role,
            "reviewer_name": self.reviewer_name,
            "decision_reason": self.decision_reason,
            "decided_at": self.decided_at.isoformat() if self.decided_at else None,
            "executed_action_type": self.executed_action_type,
            "history": self.history,
        }

    @staticmethod
    def from_dict(raw: dict[str, Any]) -> "ApprovalRecord":
        """Phase 39 — reconstructs a real, previously-persisted record
        (agent_core/approval/approval_store.py). Additive only: every field
        read here already existed in to_dict()'s output."""
        record = ApprovalRecord(
            context=ApprovalContext.from_dict(raw["context"]),
            state=ApprovalState(raw["state"]),
            approval_id=raw["approval_id"],
            created_at=datetime.fromisoformat(raw["created_at"]),
            expires_at=datetime.fromisoformat(raw["expires_at"]) if raw.get("expires_at") else None,
            reviewer=raw.get("reviewer"),
            reviewer_role=raw.get("reviewer_role"),
            reviewer_name=raw.get("reviewer_name"),
            decision_reason=raw.get("decision_reason"),
            decided_at=datetime.fromisoformat(raw["decided_at"]) if raw.get("decided_at") else None,
            executed_action_type=raw.get("executed_action_type"),
            history=list(raw.get("history", [])),
        )
        return record

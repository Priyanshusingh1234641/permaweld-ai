"""ApprovalCandidate — Phase 5 Part 9.

The Multi-Agent Orchestrator may CREATE these. Nothing in this codebase
acts on one — there is no approval workflow, no execution path, no
endpoint that takes a candidate_id and does something. Every candidate this
phase produces has requires_human_review forced True and status forced
"pending_review" — see __post_init__. Building the actual approval
system (who can approve, what happens on approval) is explicitly out of
scope for Phase 5, per instructions ("Do NOT build the complete approval
system yet").
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from agent_core.approvals.approval_types import RiskCategory


@dataclass
class ApprovalCandidate:
    event_id: str
    recommended_action: str
    risk_level: RiskCategory
    reason: str
    supporting_agents: list[str] = field(default_factory=list)
    candidate_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    requires_human_review: bool = True
    status: str = "pending_review"
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        # Phase 5 hard rule: every candidate requires human review. This is
        # not a default that a caller can quietly override by constructing
        # the dataclass with different values — it is enforced here.
        self.requires_human_review = True
        if self.status not in ("pending_review",):
            self.status = "pending_review"

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "event_id": self.event_id,
            "recommended_action": self.recommended_action,
            "risk_level": self.risk_level.value,
            "reason": self.reason,
            "supporting_agents": self.supporting_agents,
            "requires_human_review": self.requires_human_review,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
        }

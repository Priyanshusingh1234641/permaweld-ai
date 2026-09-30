"""Structured result type every agent execution returns.

Every future agent's execute() call returns an AgentResult so callers (the
dispatcher, an orchestrator, an API route) never have to guess the shape of
what came back.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class AgentStatus(str, Enum):
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"
    SKIPPED = "skipped"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class AgentResult:
    status: AgentStatus
    summary: str
    data: dict[str, Any] = field(default_factory=dict)
    findings: list[dict[str, Any]] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)
    risk_level: RiskLevel = RiskLevel.LOW
    requires_approval: bool = False
    errors: list[str] = field(default_factory=list)

    def is_ok(self) -> bool:
        return self.status in (AgentStatus.SUCCESS, AgentStatus.PARTIAL)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "summary": self.summary,
            "data": self.data,
            "findings": self.findings,
            "recommendations": self.recommendations,
            "actions": self.actions,
            "risk_level": self.risk_level.value,
            "requires_approval": self.requires_approval,
            "errors": self.errors,
        }

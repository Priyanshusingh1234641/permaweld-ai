"""Structured failure tracking — Phase 7 Part 4.

In-memory only, same explicit "document, don't hide" limitation as
agent_core/automation/event_deduplication.py and
agent_core/approval/approval_engine.py: lost on process restart, not shared
across worker processes. This is intentional — a FailureRecord is an
operational signal for THIS process's current run (feeding retry/circuit-
breaker decisions and the automation-status view), not a durable audit
record. The durable audit trail remains
agent_core/integrations/activity_logging.py, unchanged and untouched by this
module.

Captures exactly the fields Part 4 lists — nothing else. In particular, no
raw business data (client names, amounts, invoice numbers) is ever stored
here: `error_type` is a short classification string and the only free-text
field, `error_message`, is capped and is the exception's own message (which,
for every agent in this codebase, is already a generic Python error message,
never a raw record dump — see agent_core/base/base_agent.py::execute()).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

MAX_FAILURES_KEPT = 500  # mirrors activity_logging.py's own in-memory cap intent
MAX_ERROR_MESSAGE_LENGTH = 300


@dataclass
class FailureRecord:
    component: str
    error_type: str
    recoverable: bool
    workflow_id: str | None = None
    event_id: str | None = None
    agent: str | None = None
    retry_count: int = 0
    error_message: str = ""
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    failure_id: str = field(default_factory=lambda: "")

    def __post_init__(self) -> None:
        if not self.failure_id:
            import uuid

            self.failure_id = str(uuid.uuid4())
        if len(self.error_message) > MAX_ERROR_MESSAGE_LENGTH:
            self.error_message = self.error_message[:MAX_ERROR_MESSAGE_LENGTH] + "...(truncated)"

    def to_dict(self) -> dict[str, Any]:
        return {
            "failure_id": self.failure_id,
            "component": self.component,
            "workflow_id": self.workflow_id,
            "event_id": self.event_id,
            "agent": self.agent,
            "error_type": self.error_type,
            "error_message": self.error_message,
            "timestamp": self.timestamp.isoformat(),
            "recoverable": self.recoverable,
            "retry_count": self.retry_count,
        }


class FailureTracker:
    """Process-local, in-memory. See module docstring for limitations."""

    def __init__(self, max_kept: int = MAX_FAILURES_KEPT) -> None:
        self._failures: list[FailureRecord] = []
        self._max_kept = max_kept

    def record(
        self,
        component: str,
        error_type: str,
        recoverable: bool,
        workflow_id: str | None = None,
        event_id: str | None = None,
        agent: str | None = None,
        retry_count: int = 0,
        error_message: str = "",
    ) -> FailureRecord:
        record = FailureRecord(
            component=component,
            error_type=error_type,
            recoverable=recoverable,
            workflow_id=workflow_id,
            event_id=event_id,
            agent=agent,
            retry_count=retry_count,
            error_message=error_message,
        )
        self._failures.append(record)
        self._failures = self._failures[-self._max_kept:]
        return record

    def list(self, component: str | None = None, limit: int | None = None) -> list[FailureRecord]:
        records = list(reversed(self._failures))  # most recent first
        if component is not None:
            records = [r for r in records if r.component == component]
        if limit is not None:
            records = records[:limit]
        return records

    def count(self, component: str | None = None, since_seconds: float | None = None) -> int:
        import time

        records = self._failures
        if component is not None:
            records = [r for r in records if r.component == component]
        if since_seconds is not None:
            cutoff = time.time() - since_seconds
            records = [r for r in records if r.timestamp.timestamp() >= cutoff]
        return len(records)

    def summary(self) -> dict[str, Any]:
        by_component: dict[str, int] = {}
        for r in self._failures:
            by_component[r.component] = by_component.get(r.component, 0) + 1
        return {
            "total_failures": len(self._failures),
            "by_component": by_component,
            "recoverable_count": sum(1 for r in self._failures if r.recoverable),
            "non_recoverable_count": sum(1 for r in self._failures if not r.recoverable),
        }

    def reset(self) -> None:
        """Test/utility helper — not used by production code paths."""
        self._failures.clear()


_TRACKER: FailureTracker | None = None


def get_failure_tracker() -> FailureTracker:
    global _TRACKER
    if _TRACKER is None:
        _TRACKER = FailureTracker()
    return _TRACKER

"""In-memory workflow run tracker — Phase 7 Part 9 support.

Feeds the Automation Status object's `active_workflows`, `failed_workflows`,
and `last_activity` fields. Deliberately minimal: records only identifiers
and status transitions, never the workflow's payload/insight/business data
(that already lives, durably, in the activity log — see
agent_core/integrations/activity_logging.py — this tracker is a cheap,
in-memory, non-durable index over "what's running/ran recently," not a
second copy of the audit trail).

In-memory only, same documented limitation as every other Phase 5/6/7
process-local store in this codebase.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

MAX_RUNS_KEPT = 500


@dataclass
class WorkflowRun:
    run_id: str
    domain_event_type: str | None
    event_id: str | None
    status: str = "running"
    data_quality: str | None = None
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "domain_event_type": self.domain_event_type,
            "event_id": self.event_id,
            "status": self.status,
            "data_quality": self.data_quality,
            "started_at": self.started_at.isoformat(),
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
        }


class WorkflowTracker:
    def __init__(self, max_kept: int = MAX_RUNS_KEPT) -> None:
        self._runs: dict[str, WorkflowRun] = {}
        self._order: list[str] = []  # insertion order, for truncation
        self._max_kept = max_kept
        self._last_activity_ts: float | None = None

    def start(self, domain_event_type: str | None = None, event_id: str | None = None) -> str:
        run_id = str(uuid.uuid4())
        self._runs[run_id] = WorkflowRun(run_id=run_id, domain_event_type=domain_event_type, event_id=event_id)
        self._order.append(run_id)
        self._last_activity_ts = time.time()
        self._truncate()
        return run_id

    def finish(self, run_id: str, status: str, data_quality: str | None = None) -> None:
        run = self._runs.get(run_id)
        if run is None:
            return
        run.status = status
        run.data_quality = data_quality
        run.finished_at = datetime.now(timezone.utc)
        self._last_activity_ts = time.time()

    def _truncate(self) -> None:
        while len(self._order) > self._max_kept:
            oldest = self._order.pop(0)
            self._runs.pop(oldest, None)

    def active_count(self) -> int:
        return sum(1 for r in self._runs.values() if r.status == "running")

    def failed_count(self) -> int:
        return sum(1 for r in self._runs.values() if r.status in ("FAILED", "BLOCKED"))

    def recent(self, limit: int = 20) -> list[dict[str, Any]]:
        ids = list(reversed(self._order))[:limit]
        return [self._runs[i].to_dict() for i in ids if i in self._runs]

    def last_activity(self) -> str | None:
        if self._last_activity_ts is None:
            return None
        return datetime.fromtimestamp(self._last_activity_ts, tz=timezone.utc).isoformat()

    def data_quality_summary(self, limit: int = 20) -> dict[str, int]:
        ids = list(reversed(self._order))[:limit]
        summary: dict[str, int] = {}
        for i in ids:
            run = self._runs.get(i)
            if run and run.data_quality:
                summary[run.data_quality] = summary.get(run.data_quality, 0) + 1
        return summary

    def reset(self) -> None:
        """Test/utility helper — not used by production code paths."""
        self._runs.clear()
        self._order.clear()
        self._last_activity_ts = None


_TRACKER: WorkflowTracker | None = None


def get_workflow_tracker() -> WorkflowTracker:
    global _TRACKER
    if _TRACKER is None:
        _TRACKER = WorkflowTracker()
    return _TRACKER

"""Structured model for future agent activity logging.

Phase 1 does NOT introduce a new database. This module only defines the shape
of a log entry — where it eventually gets persisted is a later-phase decision.

Existing logging/storage infrastructure inspected for this decision (see
PHASE1_ARCHITECTURE_VERIFICATION.md and LIVE_SYSTEM_MAP.md for detail):
  - `login_history.json` / `server/src/auth/loginHistory.ts` — flat JSON,
    append + truncate-to-last-N pattern, no schema enforcement.
  - `fastapi_service/services/data_helpers.py::append_row_creating_file` —
    the existing openpyxl "create sheet with header row if missing, else
    append" pattern used throughout data_entry.py.
  - `data/agent_reports/*.json` — timestamped JSON report snapshots already
    written by the existing agent/orchestrator code (see
    `agents/orchestrator.py`'s report-saving behavior).
Recommendation carried into PHASE1_COMPLETION_REPORT.md: a future phase
should reuse one of these existing flat-file patterns (most likely the
timestamped-JSON-file convention already used by `data/agent_reports/`)
rather than introducing a new database, unless activity volume later
justifies one. No persistence is wired up in Phase 1.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class AgentActivityLog:
    agent_name: str
    trigger: str
    action: str
    result: str
    status: str  # "success" | "partial" | "failed" | "skipped"
    activity_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    input_summary: str = ""
    tools_used: list[str] = field(default_factory=list)
    decision_summary: str = ""
    risk_level: str = "low"
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "activity_id": self.activity_id,
            "agent_name": self.agent_name,
            "trigger": self.trigger,
            "timestamp": self.timestamp.isoformat(),
            "input_summary": self.input_summary,
            "tools_used": self.tools_used,
            "decision_summary": self.decision_summary,
            "action": self.action,
            "result": self.result,
            "status": self.status,
            "risk_level": self.risk_level,
            "error": self.error,
        }

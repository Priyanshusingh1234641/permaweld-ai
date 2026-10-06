"""Connects Phase 1's AgentActivityLog model to actual persistence, reusing
the existing flat-JSON-file logging convention already used by
`login_history.json` (append + keep only the most recent N entries) rather
than introducing a new database — this was the explicit recommendation
carried forward from Phase 1 (see
agent_core/logging/agent_activity_models.py's docstring and
PHASE1_COMPLETION_REPORT.md §5).

build_activity_log() is pure (no I/O) — safe to call from anywhere,
including tests, with no side effects.

persist_activity_log() does the actual file write. It takes an explicit
`log_dir` so tests can point it at a temp directory instead of the real
`data/agent_reports/` folder — per Phase 2's "do not modify production
data" testing rule, no test in this codebase calls persist_activity_log()
against the real data directory.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from agent_core.base.agent_result import AgentResult
from agent_core.logging.agent_activity_models import AgentActivityLog

# Phase 73A — same class of bug already fixed elsewhere (see
# agent_core/alerts/alert_acknowledgement_store.py). agent_activity_
# log.json was genuinely split between the repo-root and fastapi_service-
# cwd-resolved locations with zero activity_id overlap (860 real,
# distinct records across both). Both copies were union-merged by
# activity_id into one file at the repo-root canonical location — every
# record from both sides preserved, nothing discarded — and verified
# (merged count == sum of both originals, every original id present
# exactly once) before this fix was applied. See
# PHASE73A_DATA_INTEGRITY_REPORT.md / PHASE73A_RECONCILIATION_PROPOSAL.md
# for the full migration record.
DEFAULT_LOG_DIR = Path(__file__).resolve().parents[2] / "data" / "agent_reports"
DEFAULT_LOG_FILE = "agent_activity_log.json"
# Phase 73A — raised from 500 to 1000 after the real, approved agent_
# activity_log.json reconciliation (PHASE73A_RECONCILIATION_PROPOSAL.md)
# produced a genuine 860-record union-merge of two previously-split real
# stores; the original 500 cap (which mirrored login_history.json's own
# convention) silently truncated that merge back down to 500 on the very
# next write, discarding 26 of 30 real production automation-event
# records in the process. 1000 gives ~14% headroom over the 860 records
# that must fit — confirmed via direct code/test audit to be the ONLY
# place this constant is used (one list-slice, one function), with no
# effect on Kill Switch, automation behavior, memory, learning, RBAC, or
# any other store's own independent retention cap. See
# PHASE73A_DATA_INTEGRITY_REPORT.md for the full before/after evidence.
MAX_ENTRIES_KEPT = 1000


def build_activity_log(
    agent_name: str,
    trigger: str,
    context_summary: str,
    result: AgentResult,
) -> AgentActivityLog:
    """Pure construction — no file I/O. Safe to call in tests."""
    tools_used = []
    if isinstance(result.data, dict):
        tools_used = result.data.get("tools_used", []) or []

    decision_summary = "; ".join(f["message"] for f in result.findings) if result.findings else result.summary

    return AgentActivityLog(
        agent_name=agent_name,
        trigger=trigger,
        action=f"{agent_name}.execute()",
        result=result.summary,
        status=result.status.value,
        input_summary=context_summary,
        tools_used=tools_used,
        decision_summary=decision_summary,
        risk_level=result.risk_level.value,
        error="; ".join(result.errors) if result.errors else None,
    )


def persist_activity_log(
    log: AgentActivityLog,
    log_dir: Path | str = DEFAULT_LOG_DIR,
    log_file: str = DEFAULT_LOG_FILE,
) -> Path:
    """Appends one entry to a JSON array file, truncated to the most recent
    MAX_ENTRIES_KEPT entries — the same append+truncate shape
    server/src/auth/loginHistory.ts already uses for login_history.json.
    Returns the path written to.
    """
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / log_file

    entries: list[dict[str, Any]] = []
    if path.exists():
        try:
            with open(path, encoding="utf-8") as f:
                entries = json.load(f)
            if not isinstance(entries, list):
                entries = []
        except (json.JSONDecodeError, OSError):
            entries = []

    entries.append(log.to_dict())
    entries = entries[-MAX_ENTRIES_KEPT:]

    with open(path, "w", encoding="utf-8") as f:
        json.dump(entries, f, indent=2, default=str)

    return path

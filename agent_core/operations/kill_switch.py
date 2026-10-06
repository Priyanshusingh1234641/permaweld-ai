"""Automation Kill Switch — Phase 7 Part 7 / Part 11.

Purpose (verbatim from spec): immediately stop new automated workflows,
automated event processing, and automated execution. Must NOT delete data,
modify business records, or break manual analysis — activating/deactivating
this switch touches only its own tiny state file
(data/agent_reports/automation_kill_switch.json) and never anything else.

Unlike every other Phase 5/6/7 in-memory-only store (event dedup, approval
engine, failure tracker, circuit breakers), the kill switch's ON/OFF state IS
persisted to disk. This is a deliberate departure from the "in-memory is
fine, document the limitation" pattern those modules use: a kill switch that
silently resets to OFF on every FastAPI restart would be a genuine safety
regression (an operator turns automation off, the process restarts for any
routine reason, and automation is silently back on) — exactly the kind of
risk this phase exists to close, not reproduce. Persistence reuses the exact
durable-JSON-file convention agent_core/integrations/activity_logging.py
already established (a plain `data/agent_reports/*.json` file, tests pass an
explicit alternate directory so the real data directory is never touched).

Authorization: reuses agent_core/approval/approval_rules.py's existing
APPROVER_ROLES ({"md"}) rather than inventing a new role or permission
concept — `md` is already, per APPROVAL_ARCHITECTURE_AUDIT.md, the one role
in this application with cross-desk administrative authority, which is
exactly "genuine operational authority" as Part 11 asks for. No new role is
introduced.

Enforcement point: MultiAgentOrchestrator.run() calls
`get_kill_switch().check_automation_allowed()` before doing anything else
(before event validation, even) — see that module. This is a workflow-level
gate, not a per-agent one: "stop new automated workflows" means no workflow
starts, not that already-collected agent results are discarded mid-flight.
There is deliberately no bypass/override flag anywhere in this codebase for
an authorized caller to run a workflow while the switch is ON — Part 7's
"Manual test/admin workflows: Only allow if explicitly authorized and safe"
is satisfied by the existing, unchanged md-only role gate on `/workflow/test`
itself (Part 10/11's new endpoints do not add a way around the switch); once
the switch is ON, the simplest and safest behavior is that it blocks
everyone, including `md`, until an `md` user explicitly turns it back off.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent_core.approval.approval_rules import APPROVER_ROLES

# Phase 73A — same class of bug already fixed elsewhere (see
# agent_core/alerts/alert_acknowledgement_store.py), flagged as safety-
# critical given this module's role. The real automation_kill_switch.json
# (all 12 history entries, including 4 confirmed-production Demo Person 02
# toggles — see PHASE73A_RECONCILIATION_PROPOSAL.md §7A) was found at the
# fastapi_service-cwd-resolved location only; it was copied — never moved
# — to the repo-root canonical location, verified byte-identical, and the
# live Kill Switch state was independently re-checked via the real
# get_automation_status tool both before and after this fix went live.
# See PHASE73A_DATA_INTEGRITY_REPORT.md for the full migration record.
DEFAULT_STATE_DIR = Path(__file__).resolve().parents[2] / "data" / "agent_reports"
DEFAULT_STATE_FILE = "automation_kill_switch.json"
MAX_HISTORY_KEPT = 200


class UnauthorizedKillSwitchChangeError(Exception):
    pass


class AutomationDisabledError(Exception):
    """Raised by check_automation_allowed() when the switch is ON. Callers
    (MultiAgentOrchestrator.run(), scheduled_test_mode.run_scheduled_test())
    catch this and return a structured BLOCKED result rather than letting it
    propagate as a raw 500 — same "never crash the caller" convention as
    every other guarded path in this codebase."""


@dataclass
class KillSwitchState:
    active: bool = False
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"active": self.active, "history": self.history}


class AutomationKillSwitch:
    def __init__(self, state_dir: Path | str = DEFAULT_STATE_DIR, state_file: str = DEFAULT_STATE_FILE) -> None:
        self._state_dir = Path(state_dir)
        self._state_file = state_file
        self._state: KillSwitchState | None = None  # lazy-loaded

    # ------------------------------------------------------------------
    @property
    def _path(self) -> Path:
        return self._state_dir / self._state_file

    def _load(self) -> KillSwitchState:
        if self._state is not None:
            return self._state
        path = self._path
        if path.exists():
            try:
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._state = KillSwitchState(active=bool(raw.get("active", False)), history=list(raw.get("history", [])))
            except (json.JSONDecodeError, OSError):
                self._state = KillSwitchState()
        else:
            self._state = KillSwitchState()
        return self._state

    def _persist(self) -> None:
        state = self._load()
        self._state_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(state.to_dict(), f, indent=2, default=str)

    # ------------------------------------------------------------------
    @property
    def is_active(self) -> bool:
        return self._load().active

    def status(self) -> dict[str, Any]:
        return self._load().to_dict()

    def check_automation_allowed(self) -> None:
        if self.is_active:
            raise AutomationDisabledError(
                "Automation kill switch is ACTIVE — new automated workflows, event "
                "processing, and execution are blocked until an authorized user "
                "deactivates it."
            )

    # ------------------------------------------------------------------
    def _change(self, username: str, role: str, new_value: bool, reason: str | None) -> dict[str, Any]:
        if role not in APPROVER_ROLES:
            raise UnauthorizedKillSwitchChangeError(
                f"role {role!r} does not have operational authority to change the kill switch"
            )
        state = self._load()
        entry = {
            "changed_by": username,
            "role": role,
            "previous_value": state.active,
            "new_value": new_value,
            "reason": reason,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        state.active = new_value
        state.history.append(entry)
        state.history = state.history[-MAX_HISTORY_KEPT:]
        self._persist()
        return entry

    def activate(self, username: str, role: str, reason: str | None = None) -> dict[str, Any]:
        return self._change(username, role, True, reason)

    def deactivate(self, username: str, role: str, reason: str | None = None) -> dict[str, Any]:
        return self._change(username, role, False, reason)

    def reset(self) -> None:
        """Test/utility helper — not used by production code paths. Resets
        the in-memory view only; a test using a real temp state_dir gets a
        clean slate simply by using a fresh directory."""
        self._state = KillSwitchState()


_KILL_SWITCH: AutomationKillSwitch | None = None


def get_kill_switch() -> AutomationKillSwitch:
    global _KILL_SWITCH
    if _KILL_SWITCH is None:
        _KILL_SWITCH = AutomationKillSwitch()
    return _KILL_SWITCH

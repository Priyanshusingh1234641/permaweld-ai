"""PendingBusinessActionStore — Phase C (JARVIS Voice/Chat x Approval Center).

The real ApprovalEngine/ApprovalRecord/ApprovalContext (agent_core/approval/
approval_models.py) were built for AGENT-GENERATED recommendations — their
fields (recommended_action, reason, risk_level, supporting_agents) describe
a proposal in free text for a human to read, never a structured payload a
machine can later replay to actually perform the real business write. That
is correct and deliberately unchanged: this module does NOT touch, extend,
or wrap ApprovalContext/ApprovalRecord in any way.

What Phase C needs that ApprovalContext does not carry:
  1. WHICH concrete tool/business function this approval is for
     ("control_automation" or "record_payment_received").
  2. The EXACT structured arguments needed to actually perform that write
     once a human approves it (e.g. client name, amount, date — or action/
     job_key) — ApprovalContext.reason is free text for a human, not a
     machine-replayable payload.
  3. WHO (which authenticated human) originally requested it, so (a) the
     Approval Center can show "requested by" and (b) a non-approver
     requester (e.g. desk3) can later check on THEIR OWN proposal's status
     without being able to see anyone else's.

This store holds exactly that — one record per approval_id, created at the
SAME moment the matching ApprovalCandidate is created (see
agent_core.llm.tools.tool_control_automation and
fastapi_service.routers.ai_chat._tool_record_payment_received). It carries
NO approval state of its own (no pending/approved/rejected/executed) — the
real ApprovalEngine/ApprovalRecord remains the single source of truth for
that; `consumed` here is only a defense-in-depth idempotency flag (see
consequential_action_executor.py), never a second approval gate. This is
intentionally NOT a parallel approval system: it is purely a lookup table
from approval_id to "what to execute and who asked for it," read only by
consequential_action_executor.py and the approvals router's own
requester-identity/authorization checks.

Persistence follows the exact same lazy-`_load()` / atomic-`_persist()`
JSON-file convention already established by agent_core/approval/
approval_store.py (and, before that, CustomerIdentityStore / AutomationKillSwitch
/ TallyHistoricalStore) — not a new persistence system.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "agent_reports"
DEFAULT_STORE_FILE = "pending_business_actions.json"
MAX_RECORDS_KEPT = 2000  # mirrors approval_store.py's own bound


@dataclass
class PendingBusinessAction:
    approval_id: str
    tool_name: str  # "control_automation" | "record_payment_received"
    args: dict[str, Any]
    requested_by_username: str
    requested_by_role: str
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    consumed: bool = False
    # Set once a real execution attempt happens — never cleared. Lets the
    # Approval Center honestly report "already attempted" even for a
    # blocked (not consumed) attempt, e.g. kill-switch-blocked run_now.
    last_execution_status: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "approval_id": self.approval_id,
            "tool_name": self.tool_name,
            "args": self.args,
            "requested_by_username": self.requested_by_username,
            "requested_by_role": self.requested_by_role,
            "created_at": self.created_at.isoformat(),
            "consumed": self.consumed,
            "last_execution_status": self.last_execution_status,
        }

    @staticmethod
    def from_dict(raw: dict[str, Any]) -> "PendingBusinessAction":
        return PendingBusinessAction(
            approval_id=raw["approval_id"],
            tool_name=raw["tool_name"],
            args=dict(raw.get("args") or {}),
            requested_by_username=raw.get("requested_by_username", ""),
            requested_by_role=raw.get("requested_by_role", ""),
            created_at=datetime.fromisoformat(raw["created_at"]),
            consumed=bool(raw.get("consumed", False)),
            last_execution_status=raw.get("last_execution_status"),
        )


class PendingBusinessActionStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._records: dict[str, PendingBusinessAction] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, PendingBusinessAction]:
        if self._records is not None:
            return self._records
        path = self._path
        if not path.exists():
            self._records = {}
            return self._records
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
            self._records = {k: PendingBusinessAction.from_dict(v) for k, v in raw.items()}
        except (json.JSONDecodeError, OSError, KeyError, ValueError):
            self._records = {}
        return self._records

    def _persist(self) -> None:
        records = self._load()
        self._store_dir.mkdir(parents=True, exist_ok=True)
        payload = {k: v.to_dict() for k, v in records.items()}
        tmp_path = self._path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, default=str)
        tmp_path.replace(self._path)

    def create(self, approval_id: str, tool_name: str, args: dict[str, Any], requested_by_username: str, requested_by_role: str) -> PendingBusinessAction:
        records = self._load()
        action = PendingBusinessAction(
            approval_id=approval_id,
            tool_name=tool_name,
            args=args,
            requested_by_username=requested_by_username,
            requested_by_role=requested_by_role,
        )
        records[approval_id] = action
        if len(records) > MAX_RECORDS_KEPT:
            oldest = sorted(records.values(), key=lambda r: r.created_at)[: len(records) - MAX_RECORDS_KEPT]
            for r in oldest:
                del records[r.approval_id]
        self._persist()
        return action

    def get(self, approval_id: str) -> PendingBusinessAction | None:
        return self._load().get(approval_id)

    def mark_execution_attempted(self, approval_id: str, status: str, consumed: bool) -> None:
        """Called only by consequential_action_executor.py after a real
        execution attempt. `consumed=True` for a terminal outcome
        (executed or failed — both are final, matching ApprovalState's own
        EXECUTED/FAILED terminal-ish semantics); `consumed=False` for a
        blocked-but-retryable outcome (kill switch active), so a later
        attempt is not silently skipped."""
        record = self._load().get(approval_id)
        if record is None:
            return
        record.last_execution_status = status
        record.consumed = consumed
        self._persist()


_STORE: PendingBusinessActionStore | None = None


def get_pending_business_action_store() -> PendingBusinessActionStore:
    global _STORE
    if _STORE is None:
        _STORE = PendingBusinessActionStore()
    return _STORE


def reset_pending_business_action_store_for_tests() -> None:
    """Test-only — mirrors send_confirmation.py's own reset helper. Never
    called by production code."""
    global _STORE
    _STORE = None

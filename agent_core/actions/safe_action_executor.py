"""SafeActionExecutor — Phase 6 Part 6 / Part 7 / Part 8 / Part 12.

Two-step execution safety (Part 7): this executor's `execute()` is the
*only* path in this codebase that can produce an `EXECUTED` safe-action
record, and it refuses unless (1) an `ApprovalRecord` exists and (2) that
record's state is `APPROVED` — a human's explicit action, never an agent's
recommendation alone. See `_check_before_execution()` for the full ordered
check list from Part 12.

Idempotency (Part 8): every execution attempt is keyed by
`idempotency_key` (defaults to `f"{approval_id}:{action_type}"` if the
caller omits one, so even a caller that forgets to pass a key still cannot
double-execute the same approval/action pair). A repeated request with a
key already seen — for the *same* action_type — returns the stored
`ActionRecord` unchanged. A second, different key against an approval that
has already reached `EXECUTED` does NOT get a shortcut return of the old
record (an earlier version of this executor did that, and it was a real
bug: it let a caller request a *different*, potentially forbidden,
action_type after the fact and silently get back the original successful
result instead of a block). Instead it falls through to the normal ordered
checks in `_check_before_execution()`, where step 4 (approval must be
`APPROVED`) naturally refuses it — the approval's state is `EXECUTED`, not
`APPROVED`, so re-execution is blocked the same way any other
already-decided approval is, and a forbidden `action_type` is still caught
by the forbidden-type check that runs *before* the state check regardless.

Persistence: `SafeActionRecordStore` reuses the exact durable-JSON-append
convention `agent_core/integrations/activity_logging.py` established for
`agent_activity_log.json` (`build`/`persist` split so tests never touch the
real data directory), writing to a new, separate file
(`data/agent_reports/safe_action_records.json`) rather than mixing safe-
action records into the agent activity log, which serves a different
purpose (per-agent-run logging, not per-approved-action records).
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent_core.actions.action_types import ExecutionStatus, SafeActionType
from agent_core.actions.safe_action_registry import is_available, is_forbidden, resolve_action_type
from agent_core.approval.approval_engine import ApprovalEngine, ApprovalNotFoundError, get_approval_engine
from agent_core.approval.approval_models import ApprovalRecord, ApprovalState
from agent_core.approval.approval_rules import APPROVER_ROLES

# Phase 73A — same class of bug already fixed elsewhere (see
# agent_core/alerts/alert_acknowledgement_store.py, agent_core/learning/
# model_registry.py): bare relative Path("data") / "agent_reports",
# resolved against the importing process's cwd. The real safe_action_
# records.json was found split between the repo-root and fastapi_service-
# cwd-resolved locations; the single real copy (at the fastapi_service
# location) was copied — never moved — to the repo-root canonical
# location and verified byte-identical before this fix was applied. See
# PHASE73A_DATA_INTEGRITY_REPORT.md / PHASE73A_RECONCILIATION_PROPOSAL.md
# for the full forensic evidence and migration record.
DEFAULT_RECORD_DIR = Path(__file__).resolve().parents[2] / "data" / "agent_reports"
DEFAULT_RECORD_FILE = "safe_action_records.json"
MAX_RECORDS_KEPT = 500  # mirrors agent_activity_log.json's own truncation convention


@dataclass
class ActionRecord:
    action_id: str
    approval_id: str
    action_type: str
    idempotency_key: str
    execution_status: ExecutionStatus
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    result_summary: str = ""
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "approval_id": self.approval_id,
            "action_type": self.action_type,
            "idempotency_key": self.idempotency_key,
            "execution_status": self.execution_status.value,
            "created_at": self.created_at.isoformat(),
            "result_summary": self.result_summary,
            "error": self.error,
        }


class SafeActionRecordStore:
    """Pure `build_record()` + separate `persist()`, same split as
    activity_logging.py, for the same reason — tests must never write to
    the real data directory."""

    @staticmethod
    def build_record(approval: ApprovalRecord, action_type: SafeActionType, action_id: str) -> dict[str, Any]:
        # Deliberately narrow: only non-sensitive, already-summarized fields
        # (Part 9 — "Do not log unnecessary sensitive raw business data").
        # recommended_action/reason are the Insight Engine's own generated
        # text, not raw client/financial records.
        return {
            "action_id": action_id,
            "approval_id": approval.approval_id,
            "action_type": action_type.value,
            "event_id": approval.context.event_id,
            "recommended_action": approval.context.recommended_action,
            "risk_level": approval.context.risk_level.value,
            "supporting_agents": list(approval.context.supporting_agents),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

    @staticmethod
    def persist(record: dict[str, Any], record_dir: Path | str = DEFAULT_RECORD_DIR, record_file: str = DEFAULT_RECORD_FILE) -> Path:
        record_dir = Path(record_dir)
        record_dir.mkdir(parents=True, exist_ok=True)
        path = record_dir / record_file

        entries: list[dict[str, Any]] = []
        if path.exists():
            try:
                with open(path, encoding="utf-8") as f:
                    entries = json.load(f)
                if not isinstance(entries, list):
                    entries = []
            except (json.JSONDecodeError, OSError):
                entries = []

        entries.append(record)
        entries = entries[-MAX_RECORDS_KEPT:]

        with open(path, "w", encoding="utf-8") as f:
            json.dump(entries, f, indent=2, default=str)
        return path


class SafeActionExecutor:
    # Only these outcomes are cached and replayed verbatim under an
    # idempotency key. EXECUTED must be (Part 8's core guarantee — the
    # action itself must never run twice). FORBIDDEN and
    # ACTION_NOT_AVAILABLE are structural facts about the action_type
    # itself, independent of approval state, so replaying them is harmless
    # and consistent. NOT_APPROVED and FAILED are deliberately excluded:
    # both are time/state-dependent (an approval can move from PENDING to
    # APPROVED after a blocked attempt; a FAILED attempt may succeed on
    # retry once the underlying problem is fixed) — caching either would
    # mean a single premature attempt permanently poisons every future
    # attempt under the same (often default-derived) key. An earlier
    # version of this executor cached every outcome unconditionally, which
    # was a real bug found via live testing: calling execute() once before
    # approval, then approving, then calling execute() again with the
    # default key replayed the stale "not approved" rejection forever
    # instead of re-evaluating — silently making it impossible to ever
    # execute that approval through the default-key path.
    _CACHEABLE_STATUSES = frozenset({ExecutionStatus.EXECUTED, ExecutionStatus.FORBIDDEN, ExecutionStatus.ACTION_NOT_AVAILABLE})

    def __init__(
        self,
        engine: ApprovalEngine | None = None,
        record_dir: Path | str = DEFAULT_RECORD_DIR,
        kill_switch: Any = None,
    ):
        self._engine = engine or get_approval_engine()
        self._record_dir = record_dir
        # Phase 38 — lazy default (get_kill_switch(), the same module-level
        # singleton MultiAgentOrchestrator already uses) so importing this
        # module never touches data/agent_reports/automation_kill_switch.json;
        # tests pass an explicit instance pointed at a temp state dir.
        self._kill_switch = kill_switch
        self._by_idempotency_key: dict[str, ActionRecord] = {}
        self._by_approval_id: dict[str, ActionRecord] = {}  # informational lookup only — never a shortcut in execute()

    def execute(
        self,
        approval_id: str,
        action_type_value: str,
        executed_by_role: str,
        idempotency_key: str | None = None,
        persist: bool = True,
    ) -> ActionRecord:
        idempotency_key = idempotency_key or f"{approval_id}:{action_type_value}"

        # Idempotent replay — but only a genuine replay of the SAME
        # action_type AND only for a cacheable outcome (see
        # _CACHEABLE_STATUSES above). Reusing a key for a different
        # action_type is a caller error, not a replay, so it must not
        # silently return the earlier result either — both cases fall
        # through to the real checks below, where they are evaluated fresh.
        cached = self._by_idempotency_key.get(idempotency_key)
        if cached is not None and cached.action_type == action_type_value and cached.execution_status in self._CACHEABLE_STATUSES:
            return cached

        record = self._check_before_execution(approval_id, action_type_value, executed_by_role, idempotency_key)
        if record is not None:
            if record.execution_status in self._CACHEABLE_STATUSES:
                self._by_idempotency_key[idempotency_key] = record
            return record

        # All checks passed — perform the (safe, record-only) action.
        action_type = resolve_action_type(action_type_value)
        action_id = str(uuid.uuid4())
        approval = self._engine.get(approval_id)
        try:
            payload = SafeActionRecordStore.build_record(approval, action_type, action_id)
            if persist:
                SafeActionRecordStore.persist(payload, record_dir=self._record_dir)
            self._engine.mark_executed(approval_id, action_type.value, action_id)
            record = ActionRecord(
                action_id=action_id,
                approval_id=approval_id,
                action_type=action_type.value,
                idempotency_key=idempotency_key,
                execution_status=ExecutionStatus.EXECUTED,
                result_summary=f"{action_type.value} record created ({action_id})",
            )
        except Exception as exc:  # noqa: BLE001 — must always resolve to a FAILED record, never propagate
            self._engine.mark_failed(approval_id, str(exc))
            record = ActionRecord(
                action_id=action_id,
                approval_id=approval_id,
                action_type=action_type.value,
                idempotency_key=idempotency_key,
                execution_status=ExecutionStatus.FAILED,
                error=str(exc),
            )

        if record.execution_status in self._CACHEABLE_STATUSES:
            self._by_idempotency_key[idempotency_key] = record
        self._by_approval_id[approval_id] = record
        return record

    def get_action_for_approval(self, approval_id: str) -> ActionRecord | None:
        """Informational lookup only — never consulted by execute() itself,
        see the idempotency note in the module docstring."""
        return self._by_approval_id.get(approval_id)

    def _check_before_execution(
        self, approval_id: str, action_type_value: str, executed_by_role: str, idempotency_key: str
    ) -> ActionRecord | None:
        """Part 12, in order. Returns a non-None ActionRecord the moment any
        check fails (never raises — every failure mode must resolve to a
        clearly-labeled record, per Part 8's "fail safely")."""

        def _blocked(status: ExecutionStatus, error: str) -> ActionRecord:
            return ActionRecord(
                action_id=str(uuid.uuid4()),
                approval_id=approval_id,
                action_type=action_type_value,
                idempotency_key=idempotency_key,
                execution_status=status,
                error=error,
            )

        # 0. Kill switch (Phase 38). Checked first, before even the role
        # check, matching kill_switch.py's own documented intent that once
        # active it "blocks everyone, including md" — an approved action is
        # still a side-effect execution the switch must be able to halt.
        # Never cached under an idempotency key (see _CACHEABLE_STATUSES):
        # the switch can be deactivated later, and a cached block would
        # wrongly keep refusing execution forever after that.
        from agent_core.operations.kill_switch import get_kill_switch

        kill_switch = self._kill_switch or get_kill_switch()
        if kill_switch.is_active:
            return _blocked(
                ExecutionStatus.KILL_SWITCH_ACTIVE,
                "Automation kill switch is ACTIVE — execution is blocked until an authorized user deactivates it.",
            )

        # 1. User is authorized (checked here too, in addition to the API's
        # own role gate — the same defense-in-depth pattern
        # agent_core_test.py already uses re-checking role server-side).
        if executed_by_role not in APPROVER_ROLES:
            return _blocked(ExecutionStatus.NOT_APPROVED, f"role {executed_by_role!r} is not authorized to execute approvals")

        # 2. Action is allowed — forbidden check first: a forbidden value is
        # never a valid SafeActionType, so checking this first gives a
        # clearer error than "not available" would.
        if is_forbidden(action_type_value):
            return _blocked(ExecutionStatus.FORBIDDEN, f"{action_type_value} is a forbidden action type and can never be executed")

        action_type = resolve_action_type(action_type_value)
        if action_type is None or not is_available(action_type):
            return _blocked(ExecutionStatus.ACTION_NOT_AVAILABLE, f"{action_type_value} is not an available safe action")

        # 3. Approval exists.
        try:
            approval = self._engine.get(approval_id)
        except ApprovalNotFoundError:
            return _blocked(ExecutionStatus.FAILED, f"no approval record found for {approval_id!r}")

        # 4. Approval is APPROVED (covers "not already executed" too, since
        # EXECUTED/FAILED/REJECTED/EXPIRED are all != APPROVED — except the
        # one allowed FAILED -> EXECUTED retry, which approval_rules already
        # permits at the state-machine level).
        if approval.state != ApprovalState.APPROVED:
            return _blocked(
                ExecutionStatus.NOT_APPROVED,
                f"approval {approval_id!r} is in state {approval.state.value!r}, not APPROVED — execution refused",
            )

        # 5. Action matches approved context: this executor only ever acts
        # on the SafeActionType explicitly supplied at execute-time against
        # an approval already known to require human review for exactly
        # this kind of recommendation — there is no separate "approved
        # action_type" field to cross-check against, because Phase 5's
        # ApprovalCandidate.recommended_action is free text, not a
        # structured action selector (see action_types.py docstring). No
        # additional check is possible here beyond what steps 1-4 already
        # enforce.
        return None


_EXECUTOR: SafeActionExecutor | None = None


def get_safe_action_executor() -> SafeActionExecutor:
    global _EXECUTOR
    if _EXECUTOR is None:
        _EXECUTOR = SafeActionExecutor()
    return _EXECUTOR

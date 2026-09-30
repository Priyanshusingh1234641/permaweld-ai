"""Safe action vocabulary — Phase 6 Part 6.

`SafeActionType` — the only actions this codebase may ever execute
automatically, and only after approval (see `agent_core/approval/`). Every
one of the 6 is implemented the same way: it produces a durable, structured
*record* (via `SafeActionRecordStore` in `safe_action_executor.py`) — never a
write to any real business file (Tally, `sales_invoices.json`,
`stock_transactions.json`, `data/desk*_*/`, etc.) and never an external
message. This was a deliberate scoping decision, not a shortfall: the audit
in `SAFE_ACTION_CAPABILITY_REPORT.md` found no existing internal
task/review-queue system safe to auto-write into without either colliding
with a narrow-purpose existing file (`data/cross_desk_notifications.json` is
real, but scoped specifically to tender win/loss by `tender.py`) or invoking
a heavier existing system with its own broader side effects and no chartered
scope for Phase 6 to trigger it (`agents/orchestrator.py::MasterOrchestrator`).
The record store instead reuses the exact durable-JSON-append convention
Phase 1 already established for `agent_activity_log.json` — a genuinely
existing *pattern*, applied to a new, honestly-scoped artifact rather than a
fabricated integration with a system that isn't there.

`FORBIDDEN_ACTION_TYPES` are not a `SafeActionType` member at all — they are
not merely "unimplemented," they must be structurally impossible to select.
`safe_action_registry.is_forbidden()` checks any string against this set
before it ever reaches the executor, specifically so a value from this set
can never be executed by construction, not by a runtime toggle."""
from __future__ import annotations

from enum import Enum


class SafeActionType(str, Enum):
    CREATE_INTERNAL_TASK = "create_internal_task"
    CREATE_REVIEW_ITEM = "create_review_item"
    GENERATE_REPORT = "generate_report"
    GENERATE_FOLLOWUP_REMINDER = "generate_followup_reminder"
    MARK_FOLLOWUP_REQUIRED = "mark_followup_required"
    CREATE_ACTION_DRAFT = "create_action_draft"


# Strictly forbidden — appear as text in a recommendation only, never as an
# executable action. Listed as plain strings (not a SafeActionType) precisely
# so nothing can accidentally coerce one into a valid SafeActionType member.
FORBIDDEN_ACTION_TYPES = frozenset({
    "PAYMENTS",
    "TALLY_WRITES",
    "INVENTORY_MODIFICATIONS",
    "INVOICE_MODIFICATIONS",
    "CUSTOMER_BALANCE_CHANGES",
    "PRICE_CHANGES",
    "AUTONOMOUS_PURCHASES",
    "EXTERNAL_MESSAGES",
})


class ExecutionStatus(str, Enum):
    EXECUTED = "executed"
    FAILED = "failed"
    ACTION_NOT_AVAILABLE = "action_not_available"
    FORBIDDEN = "forbidden"
    NOT_APPROVED = "not_approved"
    # Phase 38 — the automation Kill Switch (agent_core/operations/
    # kill_switch.py) was previously only enforced at the automated-workflow
    # entrypoint (MultiAgentOrchestrator.run()), never at SafeActionExecutor
    # itself — the ONE path that can produce an EXECUTED safe-action record.
    # A human-approved-but-not-yet-executed action must still be blocked
    # while the switch is active, so this is checked first in
    # _check_before_execution(), before even the role check, matching
    # kill_switch.py's own documented "blocks everyone, including md" intent.
    KILL_SWITCH_ACTIVE = "kill_switch_active"

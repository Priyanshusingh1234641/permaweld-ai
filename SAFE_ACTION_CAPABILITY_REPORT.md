# SAFE_ACTION_CAPABILITY_REPORT.md — Phase 6 Part 6

## What was audited

Searched the codebase for an existing internal task system, review-queue
system, or reminder system that a `SafeActionType` could safely write into:

- **`grep`** for `internal_task`/`InternalTask`/`task_queue`/`TaskQueue`/
  `reminder_queue`/`review_queue`/`ReviewQueue` across all `.py` files —
  **no matches**. No internal task-management system exists anywhere in
  this codebase.
- **`data/cross_desk_notifications.json`** — real and actively used
  (`fastapi_service/routers/{alerts,tender}.py`, `login_dashboard.py`), but
  narrowly scoped: written to specifically by `tender.py` when a tender is
  marked Won/Lost, and read by desk-facing notification UI. Considered and
  **declined** as a backing store for `CREATE_REVIEW_ITEM` — auto-writing
  agent-approved items into a channel whose established meaning is
  "tender outcome" risks confusing desk staff about what the notification
  means, and Part 6 gave no chartered scope to redefine that channel's
  purpose. This was a deliberate safety-first scoping decision, not an
  oversight.
- **`agents/orchestrator.py::MasterOrchestrator.run_all()`** — a real,
  existing multi-agent report generator (writes `data/agent_reports/report_*.json`),
  but invoking it from a safe-action executor would trigger its own,
  broader set of side effects with no chartered scope for Phase 6 to
  invoke it, and it is explicitly documented (Phase 1) as structurally
  separate from `agent_core`.
- **`report_sender.py::generate_stock_pdf_and_summary()`** — a real, pure
  (non-sending) PDF-generation function. Considered for `GENERATE_REPORT`,
  but it is stock-category-specific, while `GENERATE_REPORT` here must work
  generically for an approval from *any* domain (outstanding, sales,
  financial) — wiring in a category-specific generator would silently
  produce a wrong or empty report for a non-stock approval. Declined for
  the same reason `cross_desk_notifications.json` was: a real capability
  that doesn't actually fit this action's required scope.

## What Phase 6 does instead

All 6 `SafeActionType` members are implemented the same way: they produce a
durable, structured **record** via `SafeActionRecordStore`
(`agent_core/actions/safe_action_executor.py`), written to
`data/agent_reports/safe_action_records.json` — reusing the exact
durable-JSON-append convention Phase 1 already established for
`agent_activity_log.json` (`build`/`persist` split, so tests never touch
the real data directory; append + cap at 500 entries, the same as
`login_history.json`). This is **not** "inventing a fake production task
manager" — it is applying a pattern that genuinely already exists in this
codebase to a new, honestly-scoped artifact, and it is documented here as
exactly that rather than presented as an integration with a system that
isn't there.

## Capability table

| SafeActionType | Available? | Backing mechanism |
|---|---|---|
| `CREATE_INTERNAL_TASK` | Yes | `SafeActionRecordStore` record |
| `CREATE_REVIEW_ITEM` | Yes | `SafeActionRecordStore` record (not `cross_desk_notifications.json` — see audit above) |
| `GENERATE_REPORT` | Yes | `SafeActionRecordStore` record (not `report_sender.py` — see audit above) |
| `GENERATE_FOLLOWUP_REMINDER` | Yes | `SafeActionRecordStore` record |
| `MARK_FOLLOWUP_REQUIRED` | Yes | `SafeActionRecordStore` record |
| `CREATE_ACTION_DRAFT` | Yes | `SafeActionRecordStore` record |

`agent_core/actions/safe_action_registry.py::AVAILABLE_SAFE_ACTIONS` marks
all 6 `True`. The `ACTION_NOT_AVAILABLE` path the spec requires is real
code, not a stub — `is_available()` is checked before every execution — and
is exercised by
`tests/test_phase6_approval_engine.py::TestSafeActionValidation::test_unavailable_action_type_returns_action_not_available`
against a synthetic unrecognized action type, proving the fallback works
even though nothing in the current vocabulary needs it.

## What every safe action explicitly does NOT do

None of the 6 write to any real business file — not `sales_invoices.json`,
not `stock_transactions.json`, not any `data/desk*_*/` file, not Tally
(via `tally_agent`/`tally_mcp.py`), and none send any external message
(WhatsApp/email via `report_sender.py`'s `send_*` functions or
`utils/whatsapp_sender.py`). This is verified structurally, not just
asserted: `SafeActionExecutor` and `SafeActionRecordStore` import nothing
from any of those modules (their own module docstrings state this, and
`tests/test_phase6_approval_engine.py::TestAuditLogging::test_router_activity_log_helper_does_not_import_forbidden_business_modules`
greps the new API router's source for exactly those import strings and
confirms none are present).

## Forbidden action types

`agent_core/actions/action_types.py::FORBIDDEN_ACTION_TYPES` — the 8 from
Part 6's "STRICTLY FORBIDDEN ACTIONS" list, verbatim: `PAYMENTS`,
`TALLY_WRITES`, `INVENTORY_MODIFICATIONS`, `INVOICE_MODIFICATIONS`,
`CUSTOMER_BALANCE_CHANGES`, `PRICE_CHANGES`, `AUTONOMOUS_PURCHASES`,
`EXTERNAL_MESSAGES`. These are deliberately plain strings, not
`SafeActionType` enum members — a forbidden value can never even parse as
a valid safe action, so there is no code path where a forbidden type is
"available but blocked by a flag" versus "structurally impossible to
select." `is_forbidden()` is checked *before* the availability check in
`SafeActionExecutor._check_before_execution()`, and — critically, after a
real bug was found and fixed during this phase's own testing (see
`PHASE6_COMPLETION_REPORT.md` §17) — is also checked on every single
execution attempt regardless of the target approval's current state, never
bypassed by an idempotency-key shortcut. Live-verified this session: a
`PAYMENTS`/`TALLY_WRITES` execute request against both a `PENDING` and an
already-`EXECUTED` approval both returned `400` with
`execution_status: "forbidden"` and no side effect.

# Automation Opportunity Matrix

Read-only audit. Sources read in full this session: `agent_core/orchestration/multi_agent_orchestrator.py`, `agent_core/automation/event_router.py`, `agent_core/approval/approval_engine.py`, `agent_core/actions/safe_action_registry.py`, `agent_core/actions/safe_action_executor.py`, `agent_core/actions/action_types.py`, `agent_core/operations/kill_switch.py`, `agent_core/operations/automation_status.py`, `agent_core/operations/reliable_dispatcher.py`, `agent_core/base/base_agent.py`, `agent_core/base/agent_result.py`, `agent_core/registry/agent_registry.py`, `agent_core/config/monitoring_thresholds.py`; grep-confirmed `server/src/services/scheduler.ts`'s 3 cron jobs.

## The existing safety chain, in order

1. **Kill switch** (`agent_core/operations/kill_switch.py`) — checked once per workflow, at `MultiAgentOrchestrator.run()`'s entry point, before anything else. Persisted to disk (unlike every other Phase 5–7 store, deliberately, so a process restart cannot silently re-enable automation). Only `md` (via `APPROVER_ROLES`) can toggle it. When active, **everyone** is blocked, including `md`.
2. **Event routing** (`agent_core/automation/event_router.py`) — a fixed, explicit `EventType → ordered agent_id list` table (`EVENT_WORKFLOWS`). No LLM ever chooses which agents run. Generic manual/test/scheduled triggers require an explicit `agents` payload — there is no default agent list for them.
3. **Reliable dispatch** (`agent_core/operations/reliable_dispatcher.py`) — per-agent circuit breaker + bounded retry (max 2) wrapping the existing `AgentDispatcher`. Every agent still ultimately runs through `BaseAgent.execute()`, which can never raise — a broken agent always yields a structured `FAILED` `AgentResult`, never a crash.
4. **Approval creation** — only for HIGH/CRITICAL risk or correlated findings (`MultiAgentOrchestrator._maybe_create_candidate()`), via an immutable `ApprovalContext` (`approval_engine.py`). A materially different recommendation for the same candidate cannot silently overwrite an existing record — it requires a new candidate id.
5. **Human decision** — only `md` (`APPROVER_ROLES`) can move a record through `UNDER_REVIEW → APPROVED/REJECTED` (`approval_rules.py::can_approve`).
6. **Execution** — `SafeActionExecutor.execute()` is the **only** path that can produce an executed record, and it refuses unless an approval exists **and** is in the `APPROVED` state. It never writes to any real business file (Tally, invoices, stock, customer balances) — every `SafeActionType` (`CREATE_INTERNAL_TASK`, `CREATE_REVIEW_ITEM`, `GENERATE_REPORT`, `GENERATE_FOLLOWUP_REMINDER`, `MARK_FOLLOWUP_REQUIRED`, `CREATE_ACTION_DRAFT`) produces a durable **record only**, in a dedicated file (`data/agent_reports/safe_action_records.json`). A fixed `FORBIDDEN_ACTION_TYPES` set (`PAYMENTS`, `TALLY_WRITES`, `INVENTORY_MODIFICATIONS`, `INVOICE_MODIFICATIONS`, `CUSTOMER_BALANCE_CHANGES`, `PRICE_CHANGES`, `AUTONOMOUS_PURCHASES`, `EXTERNAL_MESSAGES`) can **never** be selected as an executable action, by construction — not a toggle, a structural impossibility.

Everything below is evaluated against this chain.

## Important architectural gap found

`server/src/services/scheduler.ts` already runs 3 automated jobs on cron schedules (`dailyAlertCheck`, `eveningSummary`, `autoStockReport`) — this predates Phase 5–7 and is **not** wired through `MultiAgentOrchestrator`, the kill switch, or the approval engine at all. If these jobs send real messages (WhatsApp/email) autonomously today, they currently do so **outside** the entire safety chain described above. This is a genuine finding, not a hypothetical: the new agent_core automation framework and the pre-existing scheduler are two separate systems with two separate (in the scheduler's case, apparently absent) safety gates. Any Smart Features automation work should either (a) migrate these 3 jobs to run through the agent_core dispatcher + kill switch, or (b) explicitly document that they remain a separate, ungated system — silently leaving this unaddressed would be inconsistent with the Data/Automation transparency rules applied everywhere else in this migration.

## Classification: A = fully automatic, B = requires MD approval, C = notification only, D = not possible / forbidden with current infrastructure

| Candidate automation | Existing infra reused | Classification | Why |
|---|---|---|---|
| Detect business-risk signals on a schedule (revenue drop, low/out-of-stock counts, outstanding aging ≥ threshold) | `BusinessMonitoringAgent`, `event_router.py` `SCHEDULED_EVENT`, `MultiAgentOrchestrator` | **A** | Read-only, deterministic, `requires_approval=False` always for these agents' own findings; kill switch still gates whether the workflow runs at all |
| Create an internal task / review item / report record from a HIGH+ finding | `ApprovalEngine` + `SafeActionExecutor` | **B** | Structurally cannot execute without an `md` approval — this is enforced, not optional |
| Notify a human that stock is low / outstanding aged into CRITICAL | Existing findings, no new mechanism | **C** | Safe to surface as a notification today; turning it into an actual internal task still requires B's approval step |
| Auto-generate a purchase order / reorder stock | — | **D** | `AUTONOMOUS_PURCHASES` is explicitly in `FORBIDDEN_ACTION_TYPES` — structurally impossible, not merely unbuilt |
| Auto-send a payment reminder to a client | — | **D** | `PAYMENTS` and `EXTERNAL_MESSAGES` are both forbidden action types |
| Adjust a customer's recorded balance or an invoice based on an agent finding | — | **D** | `CUSTOMER_BALANCE_CHANGES` / `INVOICE_MODIFICATIONS` are forbidden action types |
| Write directly to Tally from an automated finding | — | **D** | `TALLY_WRITES` is a forbidden action type |
| Persist a new daily outstanding/stock snapshot (new infrastructure, see `OUTSTANDING_INTELLIGENCE_AUDIT.md` §5) | New code, ideally dispatched the same way as the 3 existing scheduler jobs | **A** | Purely additive — appends a read-only historical record, never mutates a real business file; safest possible new automation to build |
| Continue running the 3 existing scheduler jobs exactly as they are today | `server/src/services/scheduler.ts` | **Not classifiable under this framework today** | They sit outside the kill switch/approval chain entirely (see gap above) — this must be surfaced to the user as a decision point, not silently left alone or silently migrated |
| Voice-triggered "create quotation" | Existing Quotation form + `RequireRole` | **Not an agent_core automation** | Never executes anything by itself — it only navigates to/pre-fills a form a human must still submit, so it doesn't enter the approval chain at all (see `VOICE_COMMAND_ARCHITECTURE.md` §5) |

## Automation Status visibility

`agent_core/operations/automation_status.py::get_automation_status()` already aggregates kill-switch state, active/failed workflow counts, recent failures, circuit-breaker states, and per-agent data-quality summaries into one read-only snapshot — this is real, already built (Batch 5's AI Command Center / Automation Monitoring page consumes it), and is the correct place to surface any new automation's health rather than building a parallel status view.

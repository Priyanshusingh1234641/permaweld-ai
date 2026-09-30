# AUTOMATION_OPERATIONS_CAPABILITY_REPORT.md — Phase 7

## What was audited before building anything

Same methodology every prior capability report in this codebase uses
(`SAFE_ACTION_CAPABILITY_REPORT.md`, `FINANCIAL_AGENT_CAPABILITY_REPORT.md`):
search for an existing mechanism before building a new one. Findings are in
`PHASE7_ARCHITECTURE_AUDIT.md` in full; summary:

- A connection-level retry already exists (`pyClient.ts::withRetry`, 1 retry
  on `ECONNREFUSED` only) — **not reused/extended**, because it solves a
  different problem (FastAPI process not listening yet) at a different
  layer (HTTP transport, not agent dispatch). Phase 7's retry is new,
  agent-dispatch-level logic.
- IP-level rate limiting already exists (`express-rate-limit`, global
  120/min + a stricter login limiter) — **not duplicated**. Phase 7 adds
  action-scoped limiting (`event_ingestion`, `workflow_trigger`,
  `approval_execution`) that the IP-level limiter cannot express (it can't
  tell one MD triggering 50 workflows from 50 different IPs each making one
  request).
- A real per-job health signal already exists for the cron scheduler
  (`GET /api/scheduler/status`) — **left untouched**, out of scope (none of
  the three cron jobs call into `agent_core`).
- `GET /health` (both services) already exists — **left untouched**,
  deliberately unauthenticated liveness probes, not a home for real
  component checks.

## What Phase 7 built

| Capability | File | Real, verified behavior |
|---|---|---|
| Component health checks | `agent_core/operations/component_health.py` | 6 real checks, see `AUTOMATION_HEALTH_REPORT.md` |
| Aggregate health | `agent_core/operations/automation_health.py` | worst-component-wins rollup |
| Failure tracking | `agent_core/operations/failure_tracker.py` | in-memory, capped at 500, exactly the 8 required fields |
| Retry policy | `agent_core/operations/retry_policy.py` | transient-only, max 2 retries, every attempt logged — see `RETRY_POLICY.md` |
| Circuit breaker | `agent_core/operations/circuit_breaker.py` | per-agent_id, CLOSED/OPEN/HALF_OPEN — see `CIRCUIT_BREAKER_DESIGN.md` |
| Resilient dispatch | `agent_core/operations/reliable_dispatcher.py` | wires retry + circuit breaker around the real, unmodified `AgentDispatcher` |
| Kill switch | `agent_core/operations/kill_switch.py` | persisted, `md`-only, audited — see `KILL_SWITCH_SECURITY.md` |
| Rate limiting | `agent_core/operations/rate_limiter.py` | in-process, fixed-window, 3 named automation-action limiters |
| Workflow tracking | `agent_core/operations/workflow_tracker.py` | active/failed counts, recent runs, data-quality summary |
| Automation status | `agent_core/operations/automation_status.py` | combines all of the above into one read-only view |
| Operations API | `fastapi_service/routers/agent_core_operations.py` + `server/src/routes/agentCoreOperations.routes.ts` | health, automation-status, kill-switch (read/activate/deactivate), all `md`-only, JWT-gated |

## Capability table — automation-status fields (Part 9)

| Field | Populated from | Ever exposes raw business data? |
|---|---|---|
| `system_status` | `automation_health.py` rollup | No — status strings only |
| `kill_switch` | `kill_switch.py::status()` | No — active flag + audit metadata only |
| `active_workflows` / `failed_workflows` | `workflow_tracker.py` counts | No — counts only |
| `recent_workflows` | `workflow_tracker.py::recent()` | No — `run_id`, `domain_event_type`, `event_id` (a UUID, not a business identifier), `status`, `data_quality`, timestamps only |
| `recent_failures` / `failure_summary` | `failure_tracker.py` | No — `error_type` classification + a capped, generic error message (never a raw record) |
| `circuit_breakers` | `circuit_breaker.py::all_states()` | No — `agent_id`, state, counts only |
| `event_rate_limits` | `rate_limiter.py::snapshot()` | No — configured limits only |
| `last_activity` | `workflow_tracker.py` | No — a timestamp |
| `data_quality_summary` | `workflow_tracker.py` | No — a count of HIGH/MEDIUM/LOW labels, never the underlying figures |

Verified by `tests/test_phase7_operations.py::TestAutomationStatus::
test_never_exposes_raw_business_data`, which asserts the full JSON-serialized
status never contains an account number, client name, or invoice number
string.

## Part 13 — verified NO autonomous financial execution was added

- `agent_core/actions/action_types.py` (`SafeActionType`,
  `FORBIDDEN_ACTION_TYPES`) — **untouched**. Still exactly the 6
  Phase-6 safe actions and the 8 Phase-6 forbidden categories; no new
  action type was added.
- Grepped the entire `agent_core/operations/` package (all 10 new files)
  for any import of a business-write module — `smart_accounts`,
  `tally_mcp`, `report_sender`'s `send_*` functions,
  `utils/whatsapp_sender.py`, any `data/desk*_*` writer, or
  `SafeActionExecutor.execute()` itself: **zero matches**. Nothing in this
  package can write a business record, place an order, or send a message.
- The test-harness synthetic agent
  (`fastapi_service/routers/agent_core_operations.py::simulate_transient_failure`)
  never touches the real `AgentRegistry` — it builds a throwaway
  `AgentRegistry()` instance per call and registers a synthetic class into
  *that*, so it can never be reached by a real event workflow.
- Live-verified (`PHASE7_COMPLETION_REPORT.md` §"End-to-End Results"):
  `data/agent_reports/safe_action_records.json` was byte-for-byte unchanged
  (confirmed by file modification time, predating the entire Phase 7 live
  test session) across the full live test run, including the workflow that
  produced a new, critical-risk `ApprovalCandidate` — an `ApprovalCandidate`
  being created is not the same as an action being executed, and nothing in
  Phase 7 executes one.

## What this layer explicitly does NOT do

- Does not modify `server/src/services/scheduler.ts` — confirmed via a
  fresh Express startup log showing the same 3 jobs as every prior phase.
- Does not add a new role — every authorization check in this layer reuses
  `agent_core/approval/approval_rules.py::APPROVER_ROLES` (`md`).
- Does not introduce Redis, Kafka, or any external infrastructure —
  every store in `agent_core/operations/` is either in-memory
  (dedup-shaped) or a plain JSON file (kill-switch-shaped, matching
  `activity_logging.py`'s own convention).
- Does not retry or auto-execute anything the Approval Engine / Safe Action
  Framework would otherwise require a human decision for — retry only
  applies to an *agent dispatch* (read-only analysis), never to an
  approval's execution step (`SafeActionExecutor.execute()` is untouched by
  Phase 7).

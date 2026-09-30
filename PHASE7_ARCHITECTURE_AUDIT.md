# PHASE7_ARCHITECTURE_AUDIT.md — Part 1

Sources read: `PHASE5_COMPLETION_REPORT.md`, `PHASE6_COMPLETION_REPORT.md`,
`MULTI_AGENT_WORKFLOW_REPORT.md`, `APPROVAL_STATE_MACHINE.md`,
`SAFE_ACTION_CAPABILITY_REPORT.md`, `APPROVAL_SECURITY_REPORT.md`, plus direct
inspection of the actual current code (authoritative over any report where
the two might drift) — every `agent_core/*` module, `fastapi_service/main.py`
and its routers, every `server/src/routes/agentCore*.routes.ts`,
`server/src/index.ts`, `server/src/services/scheduler.ts`,
`server/src/services/pyClient.ts`, `server/src/middleware/auth.ts`, and
`tests/test_phase6_approval_engine.py`.

## 1. Existing automation components

```
Agents (agent_core/agents/*, agent_core/adapters/tally_agent_adapter.py)
  -> registered via agent_core/integrations/registration.py::register_phase2_agents()
  -> AgentRegistry (agent_core/registry/agent_registry.py) — process-wide singleton,
     agent_id -> class + allowed_roles
  -> AgentDispatcher (agent_core/orchestration/agent_dispatcher.py) — looks up,
     permission-checks, instantiates, calls .execute(context). No retry, no
     concurrency, no circuit breaking today — explicitly "deliberately simple"
     per its own module docstring.
  -> AutomationEvent (agent_core/automation/automation_event.py) — validated
     event shape; event_type (TriggerType, HOW) + domain_event_type (EventType,
     WHAT) are independent fields.
  -> event_router.resolve_workflow() (agent_core/automation/event_router.py) —
     static EventType -> ordered agent_id list, no LLM involved.
  -> EventDeduplicator (agent_core/automation/event_deduplication.py) —
     in-memory, 5-minute fingerprint window, explicitly documented as lost on
     restart / not shared across workers.
  -> MultiAgentOrchestrator (agent_core/orchestration/multi_agent_orchestrator.py)
     — sequential dispatch, PARTIAL_SUCCESS/FAILED handling, combine_insights(),
     ApprovalCandidate creation. Only accepts MANUAL_TRIGGER/TEST_TRIGGER/
     SCHEDULED_TEST_TRIGGER unless allow_unsafe_trigger=True (nothing passes
     that today).
  -> ApprovalEngine (agent_core/approval/approval_engine.py) — in-memory
     ApprovalRecord store, explicit state machine (approval_rules.py), lazy
     expiry on read.
  -> SafeActionExecutor (agent_core/actions/safe_action_executor.py) — the
     only path that can produce an EXECUTED action record; checks
     forbidden -> available -> approval-exists -> approval==APPROVED, in that
     order, before doing anything; idempotency keyed, only EXECUTED/FORBIDDEN/
     ACTION_NOT_AVAILABLE outcomes are cached.
  -> activity_logging.py (durable JSON append to data/agent_reports/agent_activity_log.json)
```

Two API surfaces expose this, both under FastAPI's shared-secret gate and
Express's JWT+role gate:
- `fastapi_service/routers/agent_core_test.py` (mounted `/agent-core-test`) —
  single-agent test routes, `/events/test` (construct+validate+dedup-check
  only, no dispatch), `/workflow/test` (runs the real orchestrator, registers
  any resulting `approval_candidate` into `ApprovalEngine`).
- `fastapi_service/routers/agent_core_approvals.py` (mounted `/agent-core`) —
  `/approvals/list`, `/approvals/{id}/get`, `/approvals/{id}/review`,
  `/approvals/{id}/approve`, `/approvals/{id}/reject`, `/approvals/{id}/execute`.

`agents/orchestrator.py::MasterOrchestrator` (Command Center) is a separate,
pre-existing system — neither imports the other, confirmed again by direct
inspection (`agent_core/orchestration/multi_agent_orchestrator.py` imports
nothing from `agents/`). Not touched by Phase 7.

## 2. Existing logging

`agent_core/integrations/activity_logging.py::build_activity_log()` (pure) /
`persist_activity_log()` (durable JSON-array append, capped at
`MAX_ENTRIES_KEPT = 500`, same append+truncate shape as
`server/src/auth/loginHistory.ts`'s `login_history.json`) writing to
`data/agent_reports/agent_activity_log.json`. Every agent-test route,
`workflow_test`, and every mutating approvals route calls this today.
`SafeActionRecordStore` (in `agent_core/actions/safe_action_executor.py`)
reuses the identical build/persist split for a second file,
`data/agent_reports/safe_action_records.json`. No log level system, no
structured error taxonomy, no per-component log stream — this is the entirety
of existing "logging" beyond Python's own unhandled-exception behavior
(which `BaseAgent.execute()` already converts to a `FAILED` `AgentResult`
rather than letting propagate — see §6).

## 3. Existing scheduler

`server/src/services/scheduler.ts` — `node-cron`, three fixed jobs
(`dailyAlertCheck` 9am, `eveningSummary` 6pm, `autoStockReport` Mon 8am), each
wrapped by `runJob()` which records `{lastRun, lastResult, lastError}` per job
name in a plain in-memory `status` object, exposed via
`GET /api/scheduler/status` (`server/src/routes/scheduler.routes.ts`, `md`-only,
`requireAuth` + inline `requireMd`) and `POST /api/scheduler/run/:job` for a
manual re-run. This is a real, already-existing per-job health signal — Phase
7 must not duplicate it, and does not: none of these three jobs call into
`agent_core` at all (`pyClient.get("/alerts")`, `/sales/years`, `/overview`,
`/notifications/send-*` only), so this scheduler is out of scope for the new
automation-health checks below, but its existing `getSchedulerStatus()` shape
(`{schedule, status: {jobName: {lastRun, lastResult, lastError}}}`) is a
useful precedent for Phase 7's own component-health record shape. Per every
prior phase's explicit instruction, this scheduler is **not modified**.

## 4. Existing retry logic

Exactly one retry mechanism exists in the whole codebase today:
`server/src/services/pyClient.ts::withRetry()` — retries an Express→FastAPI
axios call **exactly once**, and only on `ECONNREFUSED` (FastAPI not yet up
after a restart), after a fixed 300ms sleep. It is not configurable, not
logged anywhere beyond the eventual thrown error, and has nothing to do with
agent-level or workflow-level failures — it only covers "FastAPI process
itself isn't listening yet." No retry logic of any kind exists inside
`agent_core` — `AgentDispatcher.dispatch_one()` calls an agent exactly once;
`MultiAgentOrchestrator.run()` never re-attempts a failed agent. Phase 7 must
not duplicate `pyClient.ts`'s connection-level retry; the new retry policy
(Part 5) operates one layer up, at agent-dispatch level, and is a genuinely
new capability, not a re-implementation of an existing one.

## 5. Existing monitoring

- `server/src/services/scheduler.ts`'s in-memory per-job `status` (§3) — the
  only existing "is automation working" signal anywhere in this codebase.
- `fastapi_service/routers/health.py` — see §8, not real monitoring.
- `agent_core/agents/business_monitoring_agent.py` — monitors **business**
  conditions (revenue drops, stock levels, outstanding aging) via
  `agent_core/config/monitoring_thresholds.py`'s tunable thresholds; this is
  domain monitoring, not automation-infrastructure monitoring, and Phase 7
  must not conflate the two (the spec's own Part 2 list — Agent Registry,
  Event Router, Multi-Agent Orchestrator, Approval Engine, Safe Action
  Framework, Activity Logging — is about the health of the automation
  machinery itself, which nothing in this codebase currently observes).
- No dashboards, no metrics/telemetry export, no alerting-on-automation-failure
  exists today. This is a genuine gap Phase 7 is asked to fill, not an
  existing capability to avoid duplicating.

## 6. Existing failure handling

- `agent_core/base/base_agent.py::BaseAgent.execute()` — wraps every agent's
  `run()` in try/except; an unhandled exception becomes a `FAILED`
  `AgentResult` with the exception's `str()` in `errors`, never propagates.
  This is the ceiling of per-agent failure containment today — no
  classification of *why* it failed, no retry, no circuit breaking.
- `MultiAgentOrchestrator.run()` — one agent's `FAILED` result does not abort
  the workflow (`PARTIAL_SUCCESS`); all agents failing yields `FAILED`; an
  invalid event or unroutable event fails before any dispatch. Errors are
  always threaded into `warnings`, never swallowed (`MULTI_AGENT_WORKFLOW_REPORT.md`
  §"Failure handling", re-confirmed by direct code read of
  `multi_agent_orchestrator.py` lines 118-134 above).
- `SafeActionExecutor.execute()` — any exception during the (safe, record-only)
  action itself is caught and converted to a `FAILED` `ActionRecord` plus
  `ApprovalEngine.mark_failed()`; never propagates, never silently drops the
  approval's audit trail (Part 12's ordered check list is real code, not
  aspirational — verified above).
- None of this constitutes retry, backoff, or circuit-breaking — every
  failure handled today is handled exactly once, then reported. This is
  precisely the gap Parts 5-6 of this phase fill; nothing here is being
  duplicated by adding retry/circuit-breaker on top.

## 7. Existing rate limits

- `server/src/index.ts` — `express-rate-limit`, applied globally:
  `globalLimiter` = 120 requests/minute per IP on the entire `/api` prefix
  (line 56-57), plus a stricter `loginLimiter` = 5 requests/15 minutes on
  `/api/auth/login` only (line 59-60). This already covers blunt,
  IP-level request-storm protection for every route in this codebase,
  `agent_core` endpoints included.
- Nothing scoped to a specific action, role, or event fingerprint exists —
  the global limiter cannot tell "one MD triggering 50 different workflows"
  from "50 different IPs each making one request," and cannot distinguish an
  event-storm from ordinary dashboard traffic sharing the same limiter budget.
  `EventDeduplicator` (§ automation components) suppresses *identical*
  repeated events but is not a rate limiter (it does not cap distinct-event
  throughput, only collapses exact repeats within a 5-minute window).
  FastAPI itself has zero rate limiting of its own (it trusts Express's
  shared-secret + whatever Express already enforced).
- Phase 7's Part 8 rate limiting must be scoped to what's missing —
  automation-action-specific, in-process, deterministic — not a second copy
  of the IP-level `express-rate-limit` that already exists.

## 8. Existing health endpoints

- `GET /health` (`fastapi_service/routers/health.py`) — `{"status": "ok"}`,
  unconditional, no check of any kind, in `main.py`'s `_PUBLIC_PATHS` (reachable
  without the shared-secret header, since it's a plain liveness probe).
  Exactly the anti-pattern Part 2 warns against ("Do NOT simply return
  `healthy: true` without verification") — Phase 7 must not extend this
  file to do real component checks (it is deliberately public/unauthenticated
  and pre-dates any component this phase checks); a new, separate,
  authenticated endpoint is the correct home for real health data.
- `GET /health` (`server/src/index.ts` line 62) — same shape, same
  unconditional `{"status": "ok"}`, Express's own liveness probe, also not
  gated by auth.
- `GET /api/scheduler/status` (§3) — the closest thing to a *real* per-job
  health signal in this codebase, but scoped to the three cron jobs, not to
  `agent_core`.
- No endpoint anywhere reports on Agent Registry, Event Router, Multi-Agent
  Orchestrator, Approval Engine, Safe Action Framework, or Activity Logging
  health. This is the gap Part 3's new router fills.

## Summary — what Phase 7 must not rebuild

| Capability | Already exists as | Phase 7's job |
|---|---|---|
| Connection-retry (FastAPI down) | `pyClient.ts::withRetry` | Leave untouched; new retry is agent-dispatch-level |
| IP-level request throttling | `express-rate-limit` (global + login) | Leave untouched; new limiter is automation-action-level |
| Cron job status | `scheduler.ts` + `/api/scheduler/status` | Leave untouched; not part of `agent_core` |
| Per-agent exception containment | `BaseAgent.execute()` | Reuse — retry/circuit-breaker wrap *around* this, not replace it |
| Workflow-level partial-failure handling | `MultiAgentOrchestrator.run()` | Reuse — extend with kill-switch check and a resilient dispatcher, not a rewrite |
| Durable audit logging | `activity_logging.py` / `safe_action_executor.py`'s record store | Reuse for every new operations event, not a new logging system |
| Liveness probes | `GET /health` (both services) | Leave untouched; new health lives at an authenticated `/agent-core/operations/health` |

# AUTOMATION_HEALTH_REPORT.md — Phase 7 Parts 2 & 3

## What each check actually verifies (never a hardcoded `true`)

| Component | Real check performed | HEALTHY | DEGRADED | FAILED |
|---|---|---|---|---|
| Agent Registry | Calls `register_phase2_agents()` (idempotent, registers nothing new if already registered — no agent is executed) then `list_agents()`; compares against the 7 expected agent_ids | all 7 present | some expected agents missing | zero agents registered |
| Event Router | Inspects `EVENT_WORKFLOWS` + `GENERIC_EVENT_TYPES` against every `EventType` value; checks no workflow list is empty | every EventType routable, no empty workflow | an EventType has no route, or a workflow list is empty | (check itself raised) |
| Multi-Agent Orchestrator | Constructs a real `MultiAgentOrchestrator` (never calls `.run()` — no agent is dispatched); confirms `SAFE_TRIGGER_TYPES` is non-empty and `.run` is callable | constructed cleanly | — | construction raised, or `SAFE_TRIGGER_TYPES` empty |
| Approval Engine | Calls the real `get_approval_engine().list()` (read-only — triggers the engine's own lazy-expiry check on existing records, no new record created); confirms `APPROVER_ROLES`/`VALID_TRANSITIONS` are populated | populated + list() succeeds | — | either table is empty, or list() raised |
| Safe Action Framework | Structural integrity check: no `SafeActionType` value collides with a `FORBIDDEN_ACTION_TYPES` string; every `SafeActionType` has an entry in `AVAILABLE_SAFE_ACTIONS` | no violations | — | any violation found |
| Activity Logging | Checks whether the log file (or its parent directory) exists and is OS-writable (`os.access(..., os.W_OK)`) — never writes a probe entry, so a health check never itself generates log noise | writable | target directory exists but is not writable | (check itself raised) |

Every check is wrapped by `component_health.py::_safe_check()` — if a check
itself raises, the component is reported `FAILED` with the exception message
in `errors`, never an unhandled 500 (same "must never crash the caller"
convention `agent_core/base/base_agent.py::execute()` already established
for agents themselves).

`UNKNOWN` exists as a value (`component_health.py::HealthStatus`) per the
spec's 4-value scale, but none of the 6 required components produce it
today — every one of them is either directly, safely inspectable
(HEALTHY/DEGRADED/FAILED) or the check itself fails structurally (also
FAILED, via `_safe_check`). It is reserved for a future component this
process genuinely cannot introspect (e.g. a remote dependency with no local
signal at all).

## What "safe and lightweight" meant in practice

No check dispatches an agent, writes a file, or calls an external service.
The most expensive operation any check performs is
`register_phase2_agents()` (idempotent dict lookups) and `ApprovalEngine.list()`
(iterates an in-memory dict, applying only the lazy-expiry comparison that
already runs on every real `list()`/`get()` call in Phase 6). This directly
satisfies "Do NOT trigger agents merely to test health."

## Aggregation rule

`agent_core/operations/automation_health.py::get_automation_health()` —
deterministic, worst-component-wins: any `FAILED` component makes the
overall status `FAILED`; else any `DEGRADED`/`UNKNOWN` makes it `DEGRADED`;
else `HEALTHY`.

## Live result (Phase 7 Part 15)

`GET /agent-core/operations/health`, through the real, freshly-started
FastAPI (PID 1916, port 8000) + Express (PID 6500 at that point, port 4000)
stack, `md` role: `overall_status: "healthy"`, all 6 components `"healthy"`,
7 agents registered, 0 unrouted event types, 0 safe-action-framework
integrity violations, activity log file present and writable. Full response
body captured in `PHASE7_COMPLETION_REPORT.md` §"Health Monitoring".

## API

`POST /agent-core/operations/health` (FastAPI) / `GET /api/agent-core/
operations/health` (Express, same GET→POST-with-role-in-body deviation
Phase 5/6 already established and documented for every read endpoint in
this service — FastAPI has no session of its own to read a role from).
`md`-only, same role reused from `APPROVER_ROLES` (no new role invented).

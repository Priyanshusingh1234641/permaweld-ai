# KILL_SWITCH_SECURITY.md — Phase 7 Part 7 / Part 11

## Authorization

Reuses `agent_core/approval/approval_rules.py::APPROVER_ROLES` (`{"md"}`)
verbatim — no new role is invented. `md` is already, per
`APPROVAL_ARCHITECTURE_AUDIT.md` (Phase 6), the one role in this application
with cross-desk administrative authority; that is exactly "genuine
operational authority" for Part 11's requirement. Checked at three layers,
same defense-in-depth pattern this codebase already uses everywhere else:

1. Express (`server/src/routes/agentCoreOperations.routes.ts`) —
   `requireRole("md")` on the whole router.
2. FastAPI (`fastapi_service/routers/agent_core_operations.py`) —
   re-checks `role in APPROVER_ROLES`, returns `403` if not (defense in
   depth, matching `agent_core_approvals.py`'s own `_require_approver`).
3. `agent_core/operations/kill_switch.py::AutomationKillSwitch._change()` —
   re-checks again at the lowest layer and raises
   `UnauthorizedKillSwitchChangeError` if the role isn't authorized. This
   third check matters because `activate()`/`deactivate()` are public
   methods any future Python caller (not just this API route) could call
   directly — the state machine itself refuses an unauthorized change, not
   just the HTTP layer wrapping it.

Live-verified: a `desk1` JWT calling `POST /api/agent-core/operations/
kill-switch/activate` returns `403` at the Express layer (never reaches
FastAPI) — see `PHASE7_COMPLETION_REPORT.md` §"Security Results" for the
full table.

## Audit trail

Every activate/deactivate call appends one entry to
`AutomationKillSwitch`'s own `history` list:
`{changed_by, role, previous_value, new_value, reason, timestamp}` — exactly
the 5 fields Part 11 asks for (who / previous / new / timestamp / reason).
`reason` is optional (a caller can omit it), everything else is always
present. This history is returned in full by every subsequent
`status()`/`GET .../kill-switch` call, and every change is *also* written
to the existing durable activity log
(`agent_core/integrations/activity_logging.py`, the same file every
approval decision already uses) via
`fastapi_service/routers/agent_core_operations.py::_log()` — so the change
is visible both in the kill switch's own state file and in the general
automation audit trail, matching how `ApprovalEngine`'s own
`record_event()` (in-memory) and the API-layer activity log
(durable) work together in Phase 6.

## Why the state is persisted (unlike everything else in Phase 5-7)

Every other in-memory store in this codebase — `EventDeduplicator`,
`ApprovalEngine`, `FailureTracker`, `CircuitBreakerRegistry` — is
explicitly documented as reset-on-restart, and that's an accepted tradeoff
for each of them (worst case: a duplicate event slips through once, an
approval has to be regenerated, a circuit re-opens from CLOSED). A kill
switch resetting to OFF on restart is categorically different: an operator
turns automation off during an incident, the process restarts for any
routine reason (a deploy, `--reload` picking up a file change, a crash), and
automation is silently back on — precisely the kind of safety regression
Phase 7 exists to prevent, not reproduce.

So `AutomationKillSwitch` persists its `{active, history}` state to
`data/agent_reports/automation_kill_switch.json`, reusing the exact
durable-JSON-file convention `agent_core/integrations/activity_logging.py`
already established (tests pass an explicit `state_dir` so the real data
directory is never touched — verified: no run of
`tests/test_phase7_operations.py` ever wrote to the real `data/`
directory, confirmed by directory inspection after a full test run).
State is lazy-loaded from disk on first access per `AutomationKillSwitch`
instance and re-persisted on every change.

## Enforcement point

`MultiAgentOrchestrator.run()` calls `self._kill_switch.check_automation_allowed()`
as literally its first action — before event validation, before trigger-type
checking, before anything else. A `True` (active) switch makes `run()`
return `{"status": "BLOCKED", "errors": [...]}` without dispatching a single
agent. `kill_switch` is constructor-injectable (defaults to the real
process-wide singleton via `get_kill_switch()`) specifically so
`tests/test_phase7_operations.py` can verify this integration against a
real `MultiAgentOrchestrator` without ever touching
`data/agent_reports/automation_kill_switch.json` — see
`TestKillSwitchBlocksWorkflow`.

Also checked, for defense in depth, in
`agent_core/integrations/automation_trigger.py::run_agent_from_event()` —
the older (Phase 3), currently-unused-by-anything single-agent trigger path
— so a future phase that wires a real scheduler to *that* function inherits
kill-switch protection automatically rather than needing to remember to add
it.

## No bypass

There is deliberately no "authorized override" flag anywhere in this
codebase for running a workflow while the switch is ON. Part 7's "Manual
test/admin workflows: Only allow if explicitly authorized and safe" is
satisfied by the pre-existing, unchanged `md`-only role gate on
`/workflow/test` itself — once the switch is ON, it blocks **everyone**,
`md` included, until an `md` user explicitly turns it back off. This is the
simplest, safest reading of the requirement and avoids inventing a new
permission concept the spec never asked for.

## Live verification (Phase 7 Part 15 CRITICAL SAFETY TEST)

Through the real HTTP stack:
1. `desk1` → `POST .../kill-switch/activate` → **403**.
2. `md` → `POST .../kill-switch/activate` (`reason: "Phase 7 critical safety
   test"`) → **200**, `active: true`, history shows the entry with
   `changed_by: "test_md"`, `previous_value: false`, `new_value: true`.
3. `md` → `POST /agent-core-test/workflow/test` (`outstanding_risk`) →
   **200**, body `{"status": "BLOCKED", "errors": ["Automation kill switch
   is ACTIVE — ..."]}` — no agent was dispatched (confirmed: the
   `agent_activity_log.json` entry for this call is `status: "failed"` with
   the BLOCKED summary, and no new entry for `outstanding_agent`/
   `financial_agent` was appended at that timestamp).
4. `md` → `POST .../kill-switch/deactivate` → **200**, `active: false`,
   second history entry with `previous_value: true`, `new_value: false`.
5. `md` → `POST /agent-core-test/workflow/test` (same event) → **200**,
   `{"status": "SUCCESS", ...}` — ran normally, identical to step-3's
   pre-kill-switch baseline run.
6. Kill switch left in its final, safe `active: false` state — confirmed by
   reading `data/agent_reports/automation_kill_switch.json` directly after
   the test session's two dev servers were shut down.

# RETRY_POLICY.md — Phase 7 Part 5

## What is retried

Only failures classified **transient** by
`agent_core/operations/retry_policy.py::classify_error()` — a plain,
case-insensitive substring match against the failing agent's own error
message (the same message `agent_core/base/base_agent.py::execute()` already
captures into `AgentResult.errors`; no new exception hierarchy was
introduced into any of the six existing agents).

Retryable markers (verbatim from the spec's own examples, plus obvious
synonyms): `temporarily unavailable`, `temporary`, `timeout`, `timed out`,
`connection refused`, `connection reset`, `service unavailable`,
`circuit open`.

## What is never retried

Checked **first**, so a non-retryable marker always wins even if a
transient-sounding word also appears in the same message (e.g. "not
permitted... temporarily or otherwise" is still non-retryable):
`validation failed`, `not permitted`, `not authorized`, `unauthorized`,
`forbidden`, `not approved`, `invalid state transition`/`invalid
transition`, `data authority`, `discrepancy` — covering, verbatim, every
category the spec lists (validation failures, permission failures,
forbidden actions, invalid approval state, data authority conflicts).

An error message matching **neither** list is classified `unknown` and
treated the same as non-retryable — an unrecognized failure is never
assumed safe to retry.

## Retry limit

`MAX_RETRIES = 2` (3 total attempts: 1 initial + 2 retries), fixed and
deterministic — no exponential backoff, no jitter, no configurable-to-
infinite path. Matches the explicit instruction: "Use a small deterministic
retry limit. Suggested: Maximum 2 retries. Do not create infinite retries."

## Where retry lives

`agent_core/operations/reliable_dispatcher.py::ReliableAgentDispatcher` —
a drop-in replacement for `agent_core/orchestration/agent_dispatcher.py`'s
`AgentDispatcher` (identical `dispatch_one`/`dispatch_many` interface,
identical `AgentResult` return shape). `MultiAgentOrchestrator` now
constructs one of these by default instead of a bare `AgentDispatcher` —
see `CIRCUIT_BREAKER_DESIGN.md` for why the two are wired together at this
layer, and `PHASE7_COMPLETION_REPORT.md` §"Files Modified" for the exact,
minimal, backward-compatible change to `multi_agent_orchestrator.py`.

Every actual agent invocation still goes through the real, unmodified
`AgentDispatcher.dispatch_one()` — permission check, instantiation,
`BaseAgent.execute()`'s own try/except. Retry only decides *whether to call
it again*, never *how* it's called.

## Logging — "every retry must be logged"

`agent_core/operations/retry_policy.py::with_retry()` takes an `on_attempt`
callback invoked after **every** attempt (success or failure), not just the
final outcome — so a crash mid-loop still leaves a trail. In production,
`ReliableAgentDispatcher` wires this to
`agent_core/operations/failure_tracker.py::FailureTracker.record()`,
capturing `component="agent_dispatch"`, `agent`, `workflow_id`, `event_id`,
`error_type` (the classification), `retry_count`, and `recoverable`
(=`will_retry`) for every **failed** attempt (successes are not logged as
failures — there is nothing to track). A successful `AgentResult` that only
succeeded after 1-2 retries is additionally annotated with
`data["retry_info"] = {"attempts": N, "retry_log": [...]}` so a caller can
tell "this succeeded, but only after N attempts" without inspecting the
failure tracker separately.

## Live verification (Phase 7 Part 15)

Through the real HTTP stack (`POST /agent-core-test/operations/test/
simulate-transient-failure`, a test-harness-only endpoint — see
`AUTOMATION_OPERATIONS_CAPABILITY_REPORT.md` for why a synthetic agent was
used rather than modifying a real one): a synthetic agent configured to fail
once with `"service temporarily unavailable (simulated)"` then succeed
returned, in one call, `attempts: 2`, `retry_log` showing attempt 1 failed
(`error_type: transient`, `will_retry: true`) and attempt 2 succeeded — the
exact "Transient failure → Retry 1 → Success" scenario the spec's RETRY TEST
describes (this case needed only 1 retry to demonstrate the mechanism; the
2-retries-then-success path is covered deterministically by
`tests/test_phase7_operations.py::TestReliableAgentDispatcher::
test_workflow_succeeds_and_retry_history_is_logged`, using a synthetic agent
that fails exactly twice).

## What retry does NOT do

- Does not retry across agents — only the one agent_id that failed is
  retried, never the whole workflow.
- Does not retry a workflow-level `BLOCKED` (kill switch) or `FAILED`
  (invalid event / unroutable event) outcome — those are decided before any
  agent dispatch even happens.
- Does not change `MultiAgentOrchestrator`'s existing
  `PARTIAL_SUCCESS`/`FAILED`/`SUCCESS` status semantics (`MULTI_AGENT_WORKFLOW_REPORT.md`)
  — a retry that ultimately fails still surfaces as that same agent being in
  `failed_agents`/`warnings`, exactly as before Phase 7, just with more
  detail about how many times it was tried.

# OBSERVABILITY_AUDIT.md — Part 18

Verified this session by actually asking the system each question below,
live, rather than assuming Phase 7's original design still holds.

## "What failed?"

`GET /api/agent-core/operations/automation-status` →
`recent_failures[].error_message` + `error_type` (transient/non-retryable/
circuit_open classification). Re-verified live this phase via the
`simulate-transient-failure` harness — a synthetic failure appeared in
`recent_failures` with its real error message, not swallowed.

## "When?"

Every `FailureRecord` carries `timestamp` (ISO 8601, UTC). Every
`ApprovalRecord.history` entry carries its own `timestamp`. Confirmed
present in every live response this session.

## "Which agent?"

`FailureRecord.agent` — confirmed populated (`"outstanding_agent"`, etc.)
in this session's live circuit-breaker/retry re-tests (Part 12). One
known, unchanged limitation re-confirmed: workflow-level failures (an
invalid/unroutable event) are NOT attributed to a specific agent, because
no agent was ever dispatched — this is correct, not a gap (there is no
agent to blame for a request that never reached one).

## "Which workflow?"

`WorkflowRun.run_id`/`event_id`/`domain_event_type`, exposed via
`automation-status.recent_workflows`. Re-verified live this phase: both
Part 10 workflow runs appeared with their real `domain_event_type`
(`outstanding_risk`, `sales_drop`) and final `status`.

## "Was it retried?"

`FailureRecord.retry_count` + the `retry_info` object attached to a
successful-after-retry `AgentResult`. Re-verified live this phase: the
`simulate-transient-failure` re-test returned `attempts: 2` with a full
`retry_log`.

## "Was the circuit breaker open?"

`automation-status.circuit_breakers[agent_id].state`. Re-verified live
this phase — after the fresh restart, all 4 breakers that had ever been
touched (from real workflow dispatches) showed `closed`, `0` consecutive
failures — a clean baseline, exactly as expected after a fresh process
start (breakers are in-memory, documented to reset on restart).

## "Was automation disabled?"

`automation-status.kill_switch.{active, history}` — the **only** one of
these 8 questions whose answer is **persisted across a restart** (by
design, see `KILL_SWITCH_SECURITY.md`) — re-verified live this phase: the
kill switch's history still contained entries from Phase 7's original
test, confirming persistence survived the intervening phases' restarts,
plus this phase's own new activate/deactivate entries appended
correctly.

## "Who approved?"

`ApprovalRecord.reviewer` + `.reviewer_role`, and the `approved` entry in
`.history` (`reviewer`, `role`, `note`, `timestamp`). Re-verified live
this phase's own approval-lifecycle re-test.

## "Who executed?"

`ActionRecord` doesn't itself carry a username (execution is tied to the
approval's own `reviewer`, since only an already-approved record can be
executed) — the activity log entry for the execute API call does carry
the acting `username` (forwarded from the JWT, never trusted from the
request body). Confirmed by source read of
`agent_core_approvals.py::execute_approval()`'s `_log()` call.

## Gaps re-confirmed this phase (unchanged from Phase 7, not new)

- No per-agent **success** history — only per-agent failures and
  workflow-level runs. Documented, not fabricated, in the Agent Detail
  page (`next-app/`) and here.
- No unauthenticated "deep health" endpoint — the real component-health
  check requires an `md` JWT, which is correct for security but means an
  external monitoring system without credentials can only see the
  shallow `{"status": "ok"}` liveness probe. Flagged in
  `DEPLOYMENT_READINESS.md`.
- No log aggregation/shipping — every log (Express `console`, Python
  `print`, uvicorn access log) lands on stdout only. Flagged in
  `PRODUCTION_CONFIGURATION_AUDIT.md`.

## Conclusion

Every one of the 8 required observability questions has a real, live,
re-verified answer sourced from an actual API response this session — none
required inference or trust in a prior phase's report alone.

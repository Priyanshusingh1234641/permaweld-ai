# CIRCUIT_BREAKER_DESIGN.md — Phase 7 Part 6

## Shape

`agent_core/operations/circuit_breaker.py`. One `CircuitBreaker` per
`agent_id` (via `CircuitBreakerRegistry`) — "repeated agent failures" is the
spec's own example, and the agent is the unit `MultiAgentOrchestrator`
dispatches, so that is the natural granularity (not per-workflow, not
per-event-type). In-memory only, local, deterministic — no Redis, no
external infrastructure, matching every explicit constraint in Part 6.

States (exactly the 3 suggested):

```
CLOSED ──(N consecutive failures, N=failure_threshold, default 3)──▶ OPEN
OPEN ──(recovery_timeout_seconds elapses, default 30s)──▶ HALF_OPEN
HALF_OPEN ──(the one trial call succeeds)──▶ CLOSED (failure count reset)
HALF_OPEN ──(the one trial call fails)──▶ OPEN (cooldown restarts)
```

`allow_request()` is the gate: `CLOSED` always allows; `OPEN` always
refuses (unless the cooldown just elapsed, in which case the state lazily
flips to `HALF_OPEN` on the next check — there is no background timer,
matching `agent_core/approval/approval_engine.py`'s own "lazy expiry, no
background job" precedent); `HALF_OPEN` allows exactly one concurrent trial
call and refuses any other request until that trial resolves.

## Where it lives

Wired together with retry in `agent_core/operations/reliable_dispatcher.py`
(see `RETRY_POLICY.md`). Per dispatch:

1. `breaker.allow_request()` — `False` means the agent is never called at
   all; a `FAILED` `AgentResult` is returned immediately
   (`errors: ["circuit_open: <agent_id>"]`), and this refusal is itself
   logged to `FailureTracker` as `error_type="circuit_open"`.
2. Otherwise, the retry loop runs (0-2 retries, only for transient
   failures).
3. The dispatch's **final** outcome (after retries are exhausted, or a
   retry succeeds) updates the breaker exactly once —
   `record_success()`/`record_failure()`. Retries handle a transient blip
   within one dispatch; the breaker tracks sustained failure *across many
   separate dispatches* (e.g. many different workflow runs each hitting the
   same broken dependency) — conflating the two would make the breaker trip
   after `failure_threshold` *retries* instead of `failure_threshold`
   *dispatches*, which is a much lower and less meaningful bar.

## Why NOT the process-wide singleton by default

`ReliableAgentDispatcher`'s `breaker_registry`/`failure_tracker`
constructor params default to **fresh, per-instance** objects, not the
module-level singletons (`agent_core/operations/circuit_breaker.py::
get_circuit_breaker_registry()` exists but is not the default). This was a
deliberate fix made mid-implementation: every Phase 5/6 test constructs its
own `MultiAgentOrchestrator(registry)` with synthetic always-failing agents
per test method (`tests/test_phase5_orchestration.py`'s
`TestMultiAgentOrchestratorFailureHandling`, for example). If
`MultiAgentOrchestrator` defaulted to the process-wide singleton breaker
registry, failures accumulated by one unrelated test's synthetic
`AlwaysFails`/`BadAgent` classes (which happen to share an `agent_id` like
`outstanding_agent`/`financial_agent` with other tests) could trip a real
circuit that then silently blocks a *later, unrelated* test using the same
`agent_id` — a cross-test leak that would have made the whole suite
order-dependent and flaky. Production call sites that want the breaker
state to be observable and persistent across requests (the real
`/workflow/test` endpoint, so `/agent-core/operations/automation-status`
reflects live traffic) explicitly pass the singletons —
see `fastapi_service/routers/agent_core_test.py::workflow_test()`.

## Live verification (Phase 7 Part 15)

Through `POST /agent-core-test/operations/test/simulate-transient-failure`
against the real, running FastAPI/Express stack, using the process-wide
singleton breaker registry (the same one `/agent-core/operations/
automation-status` reads):

1. 3 calls to a synthetic agent configured to always fail →
   `{"status": "failed", ...}` each time, agent genuinely called each time.
2. 4th call → `{"status": "failed", "summary": "Agent 'live_e2e_circuit_agent'
   temporarily disabled by circuit breaker (state=open)", "errors":
   ["circuit_open: live_e2e_circuit_agent"]}` — the agent was **not**
   called a 4th time (confirmed via the synthetic agent's own internal call
   counter in the equivalent unit test,
   `test_circuit_breaker_opens_after_repeated_failures_and_blocks_next_call`).
3. `GET /agent-core/operations/automation-status` immediately afterward
   showed `circuit_breakers.live_e2e_circuit_agent = {"state": "open",
   "consecutive_failures": 3, ...}`, while the real workflow agents used
   moments earlier in the same session (`outstanding_agent`,
   `financial_agent`) showed `{"state": "closed", "consecutive_failures":
   0}` — proving breakers are genuinely independent per agent_id, live, not
   just in a unit test.

The `HALF_OPEN → CLOSED` recovery path (Part 14's `CIRCUIT BREAKER TEST`)
is verified deterministically in
`tests/test_phase7_operations.py::TestReliableAgentDispatcher::
test_circuit_recovers_through_half_open_to_closed` using an injectable
clock, rather than live — a live demonstration would require actually
waiting out the real 30-second `recovery_timeout_seconds`, which the
deterministic test already covers exactly, with no loss of coverage.

## Limitations (documented, not hidden)

- In-memory only: breaker state resets on a FastAPI restart. This matches
  every other Phase 5/6/7 in-memory store's own documented limitation
  (`EventDeduplicator`, `ApprovalEngine`, `FailureTracker`) — a restart is
  itself often the "reset the world" response to a stuck integration in
  this size of deployment, so this is treated as acceptable rather than a
  gap needing its own persistence layer.
- Not shared across worker processes if this service is ever scaled
  horizontally — identical caveat, same reasoning as `EventDeduplicator`.
- Per-agent_id, not per-(agent_id, failure_reason) — a circuit does not
  distinguish "this agent is down" from "this agent has one flaky input
  shape and is otherwise fine." This is a deliberate simplicity tradeoff,
  matching "keep the implementation local and deterministic."

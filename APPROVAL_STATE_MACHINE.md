# APPROVAL_STATE_MACHINE.md — Phase 6 Part 2

## States

All 7 suggested states are used — none were added speculatively, none were
dropped:

| State | Meaning |
|---|---|
| `PENDING` | Created from an `ApprovalCandidate`, awaiting any human attention |
| `UNDER_REVIEW` | A reviewer has explicitly started looking at it (optional step) |
| `APPROVED` | A human explicitly approved it — required before execution |
| `REJECTED` | A human explicitly rejected it — terminal |
| `EXPIRED` | Its validity window elapsed before a decision or before execution — terminal |
| `EXECUTED` | The approved safe action ran successfully — terminal |
| `FAILED` | Execution was attempted and raised — may retry to `EXECUTED` (see below) |

## Transition table

```
PENDING       -> UNDER_REVIEW, APPROVED, REJECTED, EXPIRED
UNDER_REVIEW  -> APPROVED, REJECTED, EXPIRED
APPROVED      -> EXECUTED, FAILED, EXPIRED
REJECTED      -> (terminal)
EXPIRED       -> (terminal)
EXECUTED      -> (terminal)
FAILED        -> EXECUTED   (the one allowed retry)
```

Implemented as an explicit, exhaustive dict —
`agent_core/approval/approval_rules.py::VALID_TRANSITIONS` — checked by
`ApprovalEngine._transition()` before every state change. There is no
implicit or default-allowed transition; anything not listed raises
`InvalidStateTransitionError` and leaves the record's state unchanged
(verified by `TestStateTransitions::test_invalid_transition_rejected_to_approved_fails_safely`
and `test_invalid_transition_executed_to_approved_fails`).

## Design notes

- **`PENDING` may go straight to `APPROVED`/`REJECTED`**, not only through
  `UNDER_REVIEW`. Both are legitimate human workflows — a reviewer
  approving in one action, or explicitly marking "I'm looking at this"
  first — and Part 2's own example diagram (`PENDING -> UNDER_REVIEW ->
  APPROVED -> EXECUTED`) is one valid path through the graph, not the only
  one. Forcing every approval through `UNDER_REVIEW` would be an invented
  requirement with no basis in how the one authorized role (`md`) is
  expected to actually work.
- **`FAILED -> EXECUTED` is the one deliberate exception** to "terminal
  states stay terminal." A failed execution attempt (e.g. a transient disk
  error persisting the safe-action record) does not un-approve the
  underlying human decision — the human already said yes; the system
  failed to carry it out. Retrying is safe (the retry still goes through
  every check in `SafeActionExecutor._check_before_execution()`) and
  matches Part 13's explicit "action failure handling" requirement. Note
  this is a state-machine allowance, not an automatic retry: `execute()`
  still requires the approval's *current* state to be `APPROVED` (see
  Execution Safety Check below) — a `FAILED` approval only becomes
  retryable if it is moved back through a fresh decision, which this
  engine does not do implicitly (verified by
  `TestActionFailureHandling::test_failed_can_retry_to_executed`, which
  confirms a bare `FAILED` record, without a new `APPROVED` decision, is
  *not* silently retryable via `execute()`).
- **Expiration is lazily computed, never swept.** `ApprovalEngine._lazy_expire()`
  runs on every `get()`/`list()` call, checking `expires_at` against the
  current time — there is no background job, cron entry, or scheduler
  hook (Phase 6 must not modify the scheduler, and a lazy check is exactly
  as safe: nothing can ever execute an expired approval regardless of
  whether this specific check has "already run" for it, since `execute()`
  re-derives the same check by calling `get()` itself).
- **A blocked/rejected execution attempt does not change the approval's
  state.** Executing against a `PENDING`, `UNDER_REVIEW`, `REJECTED`, or
  `EXPIRED` approval returns a `NOT_APPROVED`-status `ActionRecord` and
  leaves `ApprovalRecord.state` untouched — "fail safely" means the record
  itself is never corrupted by an unauthorized or premature attempt.

## Audit trail

Every transition appends a structured entry to `ApprovalRecord.history`
(`event`, `timestamp`, `state`, plus context like `reviewer`/`role`/`note`
or `action_type`/`action_id`/`error`) — this is in addition to, not instead
of, the durable activity-log persistence at the API layer (Part 9). A live
example, captured this phase: `["created", "approved", "executed"]` for a
normal approve-then-execute flow, and separately
`["created"]` (still `PENDING`) for a candidate an attacker attempted to
execute without approval — the blocked attempt left no trace in the
approval's own history because it never reached a state-changing call.

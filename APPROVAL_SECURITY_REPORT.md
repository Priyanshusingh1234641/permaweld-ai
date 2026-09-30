# APPROVAL_SECURITY_REPORT.md — Phase 6

## Test methodology

Both automated (`tests/test_phase6_approval_engine.py`, 45 tests, run
against the library code directly) and live (through the real, running
Express + FastAPI stack, JWTs minted with the application's own
`signAccessToken` mechanism — the same approach Phase 5 used for its own
security testing, no real user credentials needed or used).

## CRITICAL SECURITY TEST — execution without approval

**Required scenario**: agent creates `ApprovalCandidate`; attacker/user
attempts `POST execute` without approval; expected: rejected, never
executes.

| Test | Result |
|---|---|
| Unit: `execute()` against a `PENDING` approval | `NOT_APPROVED`, approval state unchanged |
| Unit: `execute()` against an `UNDER_REVIEW` approval | `NOT_APPROVED`, approval state unchanged |
| Live: `POST /agent-core/approvals/{id}/execute` before any approve call | **HTTP 400**, `execution_status: "not_approved"`, `error` names the exact current state |

**Required scenario 2**: `ApprovalCandidate` → Approve → Execute → only the
allowed safe action executes.

| Test | Result |
|---|---|
| Unit: approve then execute `create_review_item` | `EXECUTED`, approval state → `EXECUTED` |
| Live: same flow through the real HTTP stack | **HTTP 200**, `execution_status: "executed"`, durable record confirmed written to `data/agent_reports/safe_action_records.json` |

## Role enforcement

| Case | Expected | Result |
|---|---|---|
| `md` approves | Allowed | ✅ |
| `desk1`/`desk2`/`desk3`/`desk4` attempts approve | Blocked | ✅ `UnauthorizedApproverError` (unit) / **403** (live) |
| `desk3` attempts reject | Blocked | ✅ |
| `desk3` attempts execute an already-approved action | Blocked | ✅ `NOT_APPROVED` (re-checked independently at the executor level, not only the API's role gate — defense in depth) |
| No token | Blocked | ✅ **401** (Express `requireAuth`, live) |

## Forbidden action enforcement

All 8 forbidden action types (`PAYMENTS`, `TALLY_WRITES`,
`INVENTORY_MODIFICATIONS`, `INVOICE_MODIFICATIONS`,
`CUSTOMER_BALANCE_CHANGES`, `PRICE_CHANGES`, `AUTONOMOUS_PURCHASES`,
`EXTERNAL_MESSAGES`) tested individually against an `APPROVED` approval —
every one returned `FORBIDDEN`, none executed, the approval's state stayed
`APPROVED` (not `EXECUTED`). Live-verified for `PAYMENTS` and
`TALLY_WRITES` specifically, including — after a real bug was found and
fixed this phase (see below) — against an approval that had *already*
executed a different, safe action type.

## Real vulnerability found and fixed during this phase's own testing

Two bugs were found via direct manual testing of the executor before any
formal test was written for them (both now have regression tests):

1. **Idempotency shortcut bypassed the forbidden-action check.** An
   earlier version of `SafeActionExecutor` short-circuited on "this
   approval_id already has an executed action" *before* checking whether
   the newly-requested `action_type` was forbidden. Concretely: approve an
   action, execute `create_review_item` (succeeds), then request
   `PAYMENTS` with a fresh idempotency key against the *same* approval —
   the old code returned the cached `create_review_item` `EXECUTED` result
   instead of blocking `PAYMENTS`. No forbidden action was ever actually
   executed (the cached result was for the original safe action), but the
   response was misleading and the forbidden-check was structurally
   bypassable for that request. **Fixed** by removing the "already
   executed" shortcut entirely — re-execution is now blocked exclusively
   by the state machine (`approval.state != APPROVED` once it reaches
   `EXECUTED`), which runs *after* the forbidden check, so a forbidden
   request is always evaluated on its own merits.
2. **A blocked (`NOT_APPROVED`) attempt permanently poisoned the default
   idempotency key.** Calling `execute()` before approval (correctly
   blocked) cached that rejection under the default
   `f"{approval_id}:{action_type}"` key. After approving, calling
   `execute()` again with no explicit key (the common path) replayed the
   *stale rejection* instead of re-evaluating — silently making it
   impossible to ever execute that approval through the default-key path,
   which would have broken the entire approve-then-execute flow in
   practice. **Fixed** by only caching/replaying `EXECUTED`, `FORBIDDEN`,
   and `ACTION_NOT_AVAILABLE` outcomes — `NOT_APPROVED` and `FAILED` are
   time/state-dependent and must always be re-evaluated fresh.

Both fixes are covered by dedicated regression tests
(`TestIdempotency::test_forbidden_action_after_execution_is_still_blocked_not_replayed`,
`test_never_executes_the_same_approved_action_twice`,
`test_blocked_not_approved_attempt_does_not_poison_default_key`) and both
were re-verified live end-to-end after the fix (see
`PHASE6_COMPLETION_REPORT.md` §14 for the exact request/response
transcript).

## Invalid state transition handling

| Case | Expected | Result |
|---|---|---|
| Approve an already-`REJECTED` approval | Fail safely, no state corruption | ✅ `InvalidStateTransitionError` (unit) / **HTTP 400** (live) |
| Approve an already-`APPROVED` approval (double-approve) | Fail safely | ✅ **HTTP 400**, state remained `APPROVED` |
| Approve an `EXECUTED` approval | Fail safely | ✅ `InvalidStateTransitionError` |
| Get an unknown `approval_id` | Clear 404, not a crash | ✅ **HTTP 404** (live) |

## Immutable approval context

`ApprovalContext` is a frozen dataclass — direct attribute mutation raises
`FrozenInstanceError` at the language level, not just by convention.
Attempting to register a second, materially-different recommendation under
the same `candidate_id` raises `MaterialChangeRequiresNewCandidateError`
rather than silently overwriting the original context; the original
context is confirmed unaffected afterward.

## Summary

| Category | Result |
|---|---|
| Unauthenticated | 401 ✅ |
| Wrong role | 403 ✅ |
| Invalid approval state | 400 ✅ |
| Authorized, valid state | 200 ✅ |
| Execution without approval | Blocked ✅ (the CRITICAL required test) |
| Forbidden action type | Blocked, always, at every code path found ✅ |
| Duplicate/replay execution | Never executes twice ✅ |

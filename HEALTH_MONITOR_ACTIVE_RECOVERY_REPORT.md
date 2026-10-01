# Health Monitor Active-Recovery Extension — Completion Report

Implements the alternative supervision mechanism proposed in
`PRODUCTION_FINALIZATION_PLAN.md` §4.2a, after two disposable Task
Scheduler dry-runs (see `FASTAPI_PROCESS_INVESTIGATION.md` and the plan's
own §4.2a) proved that a scheduled task's `RestartOnFailure` setting does
**not** restart a process that started successfully and later crashed —
only a genuine launch failure. This report covers what was built, every
test run and its real result, the duplicate-process-risk analysis you
asked for, and what remains before this provides real production
protection.

**No live service was stopped, restarted, or modified. No scheduled task
was registered or changed. `PermaweldDailyBackup` and `PermaweldHealthCheck`
are untouched.** Confirmed throughout, evidence below.

---

## 1. What was built

**Files changed**: `health_monitor.py` (extended), `tests/test_health_monitor.py`
(extended + 2 existing tests fixed — see §3).

- `RECOVERY_TASK_NAMES`: maps each of the 4 existing health checks
  (`express`, `fastapi`, `fastapi_ready`, `nextapp`) to the Scheduled
  Task that would relaunch its underlying process. `fastapi` and
  `fastapi_ready` deliberately map to the **same** task name
  (`PermaweldFastAPI`) — both are checks against the one real FastAPI
  process.
- `_schtasks_run(task_name)`: the real recovery action — `schtasks /run
  /tn <task_name>`, a direct on-demand launch. Confirmed reliable in
  every dry-run test in the prior investigation; not subject to the
  `RestartOnFailure` limitation, since it doesn't depend on that
  mechanism. Never raises — any failure (task not yet registered,
  `schtasks.exe` missing, timeout) degrades to a logged `False`.
- `attempt_recovery(results, run_fn=None)`: on every poll, collects the
  **set** of unique task names behind every currently-down check
  (deduplicating `fastapi`/`fastapi_ready` into one `PermaweldFastAPI`
  entry), then calls `run_fn` (defaults to the real `_schtasks_run`) once
  per unique task name. Returns `{}` when everything is healthy — the
  common case on every real poll today.
- `main()` now accepts and threads through a `run_fn` parameter
  (mirroring the existing `send_email_fn` injection pattern exactly),
  calls `attempt_recovery()` after the existing alert logic, and returns
  `recovery_attempts` alongside the existing `results`/`transitions`/
  `alert_sent` keys.
- **The existing alert-on-transition logic is completely unchanged** —
  same `diff_transitions()`, same `send_alert()`, same email-only-on-
  state-change behavior. Recovery attempts are deliberately made on
  **every** poll while a service is down (not just the transition poll),
  since each attempt is cheap and `MultipleInstancesPolicy: IgnoreNew`
  (already part of every task design in the plan) makes a redundant
  attempt harmless — this is a different, and correct, cadence from the
  alert, not an inconsistency.

## 2. Duplicate-process-risk analysis (your explicit ask)

Four independent layers, each verified, not assumed:

1. **Within a single poll — deduplication by task name.** Directly
   tested (`test_fastapi_and_fastapi_ready_both_down_trigger_exactly_one_deduplicated_attempt`):
   both FastAPI checks down → exactly one `schtasks /run /tn
   "PermaweldFastAPI"` call, never two.
2. **The monitor itself cannot run twice concurrently.** Checked
   `PermaweldHealthCheck`'s own real, registered XML
   (`schtasks /query /tn "PermaweldHealthCheck" /xml`):
   `<MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>` —
   confirmed already in place, so two overlapping health-check runs (and
   thus two overlapping sets of recovery attempts) cannot happen.
3. **Each recovery task's own `MultipleInstancesPolicy: IgnoreNew`**
   (already part of every task design in `PRODUCTION_FINALIZATION_PLAN.md`
   §4.3, not yet registered) — once registered, if Task Scheduler still
   considers a prior launch "running," a redundant `/run` is ignored by
   Task Scheduler itself, not relied upon as a property of this code.
4. **OS-level port-bind exclusivity, as the final backstop.** Already
   confirmed earlier in this engagement for all three services in
   production mode (Express/FastAPI fail fast on `EADDRINUSE`; `next
   start` in production mode does *not* auto-increment to a different
   port — confirmed directly from the installed `next@16.3.4` source).
   Even in a worst-case race (a false-positive health check fires `/run`
   while the real service is already up, started either manually or by
   the task), the result is a short-lived, failed extra launch attempt,
   never a sustained duplicate.

**Conclusion: no code path in this extension can produce two
simultaneously-serving instances of any of the three services.**

## 3. Test results

```
.venv/Scripts/python.exe -m pytest tests/test_health_monitor.py -v
```
**23 passed**, 0 failed, 14.18s. Full breakdown:

| Class | Tests | What it proves |
|---|---|---|
| `TestCheckFunctionsDetectRealFailure` | 4 | Unchanged — pre-existing |
| `TestRunChecksAndTransitions` | 5 | Unchanged — pre-existing |
| `TestSendAlertNeverOpensRealSmtp` | 3 | Unchanged — pre-existing, **proves the existing alert mechanism is untouched** |
| `TestMainEndToEndSimulatedFailure` | 2 | **Updated** (see below) — end-to-end outage→recovery, now also asserting the correct recovery-attempt call pattern |
| `TestAttemptRecoveryNeverTouchesRealSchtasks` | 7 | **New** — every duplicate-risk scenario in §2, item 1, plus: no attempt when healthy, one attempt per distinct down service, an unmapped check name is silently skipped (not an error), a failed attempt is recorded as `False` not raised |
| `TestSchtasksRunRealImplementationNeverRaises` | 2 | **New** — calls the REAL `_schtasks_run` (not mocked) against (a) `"PermaweldExpress"` — today's actual real production state, confirmed not registered immediately before the test run — and (b) a nonsense name; both correctly return `False`, never raise |

**A real bug was caught and fixed before this run**: the two pre-existing
tests in `TestMainEndToEndSimulatedFailure` call `hm.main()` without
specifying `run_fn` — with the new code, that silently defaults to the
**real** `_schtasks_run`, which would have shelled out to a real
`schtasks /run /tn "PermaweldExpress"` during every test run (harmless in
effect, since that task doesn't exist, but a real subprocess call during
what must be a pure unit test, and not the intended test boundary). Both
were updated to inject a mocked `run_fn`, with added assertions
confirming the correct call pattern (`mock_run.assert_called_once_with("PermaweldExpress")`
while down, `mock_run.assert_not_called()` once recovered).

### Live-adjacent verification (not touching any mocked test harness)

1. **Real services, mocked `send_email_fn`/`run_fn`**:
   ```
   RESULTS: all 4 checks True
   TRANSITIONS: []
   ALERT_SENT: False
   RECOVERY_ATTEMPTS: {}
   mock_send called: False
   mock_run called: False
   ```
2. **Real services, fully unmocked `main()`** (safe specifically because
   step 1 already proved nothing would be invoked) — exercises the real
   `AlertAgent` import and the real `_schtasks_run` default end-to-end:
   same result, `ALERT_SENT: False`, `RECOVERY_ATTEMPTS: {}`. No email
   sent, no `schtasks` process spawned, confirmed by the empty
   `recovery_attempts` dict (if `_schtasks_run` had been called, that
   dict would be non-empty regardless of its boolean result).

This is the direct, concrete answer to "confirm existing email alerts
still work": the exact same `send_alert()`/`diff_transitions()` code path
ran, untouched, against the real services, and produced the identical
"no alert, nothing changed" result it always has.

### Scope of "all relevant tests"

`health_monitor.py` is imported by exactly one file in the entire
repository — `tests/test_health_monitor.py` (confirmed via a full-repo
grep). This change cannot affect any other test's behavior; re-running
the full ~1500-test backend suite would not add evidence, so it was not
re-run for this isolated, single-file change.

## 4. What this does NOT yet do — remaining production blockers

1. **RESOLVED since this report was written.** `PermaweldExpress`/
   `PermaweldFastAPI`/`PermaweldNextApp` have since been registered and,
   further, a full live recovery test (all three services, one at a
   time) has been run against them — see `PRODUCTION_RECOVERY_TEST_REPORT.md`.
   All three: **PASS**. This extension now provides real, demonstrated
   protection, not just a tested-but-inert mechanism.
2. **The ~5-minute recovery latency is inherent, not a bug** —
   `PermaweldHealthCheck`'s own poll interval. Stated plainly in both
   this report and the plan: a real downgrade from the originally-hoped-
   for ~1-minute `RestartOnFailure` latency (which, per the investigation,
   never actually worked for a real crash), but still a large
   improvement over no recovery at all.
3. **Phase B (NSSM/real Windows Service)** remains the better long-term
   answer — a real service's recovery actions genuinely monitor the
   process, with no analog to the launch-vs-exit-code limitation found
   here. Still blocked on administrator access, unchanged from before.
4. **The TLS/HTTPS cutover** (`PRODUCTION_FINALIZATION_PLAN.md` §3.4
   Phase 3) remains entirely separate and unapproved — nothing in this
   report changes that.
5. **RESOLVED.** This code has now been exercised against a real crash of
   all three real services, one at a time (next-app, Express, FastAPI),
   including a controlled, atomic tree-kill for FastAPI's stub+child
   pair specifically to respect the established process relationship.
   All three recovered through the intended mechanism within 19-28
   seconds, with no duplicate instance and no business-data mutation.
   Full evidence: `PRODUCTION_RECOVERY_TEST_REPORT.md`.

## 5. Live-state confirmation (immediately before and after this work)

| Check | Before | After |
|---|---|---|
| Express PID / health | `9484` / `{"status":"ok"}` | `9484` / `{"status":"ok"}` — unchanged |
| FastAPI PID pair / health | `21692`/`22568` / `{"status":"ok"}` | `21692`/`22568` / `{"status":"ok"}` — unchanged |
| next-app PID / port | `25344` / `:3000` listening | `25344` / `:3000` listening — unchanged |
| `PermaweldDailyBackup` | `Ready` | `Ready` — unchanged |
| `PermaweldHealthCheck` | `Ready` | `Ready` — unchanged |
| `PermaweldExpress`/`FastAPI`/`NextApp` | Not registered | Not registered — unchanged |

**This table reflects the state at the time this report was originally
written** (the code-change work, before registration). The three tasks
were registered in a later turn, and a full live recovery test was then
run against them — all PIDs above have since legitimately changed as a
direct result of that test (each service was deliberately crashed and
recovered once). See `PRODUCTION_RECOVERY_TEST_REPORT.md` for the
current PIDs and the complete before/after of that work; this table is
kept as-is rather than silently rewritten, consistent with how this
engagement has handled every other superseded claim.

**Bottom line**: a real, tested, evidence-backed fix for the
`RestartOnFailure` limitation now exists in code and is proven safe
against the live system, but it has no effect until the three recovery
tasks are actually registered — that remains the next decision point,
separate from this one.

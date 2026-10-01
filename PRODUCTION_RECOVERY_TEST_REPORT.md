# Production Recovery Test Report

A controlled, live recovery test of all three newly-registered Scheduled
Tasks (`PermaweldFastAPI`, `PermaweldExpress`, `PermaweldNextApp`),
against the real running services, one at a time, in the order next-app
→ Express → FastAPI. This is the first time the active-recovery
mechanism built in `HEALTH_MONITOR_ACTIVE_RECOVERY_REPORT.md` has been
exercised against a real outage rather than a mock.

**Result: all three PASS.** Full evidence below — timestamps, PIDs, and
log lines are reproduced directly from the real system, not summarized
from memory.

---

## Pre-test checks (11:56 AM baseline, before Test 1)

| Check | Result |
|---|---|
| Express health | `{"status":"ok"}`, PID `9484`, started `30-09-2026 19:13:44` |
| FastAPI health | `{"status":"ok"}` / `/health/ready` `READY`, PIDs `21692`(child)/`22568`(parent), started `01-10-2026 09:04:13` |
| next-app health | `200` on `:3000`, PID `25344`, started `30-09-2026 19:13:58` |
| `PermaweldFastAPI`/`Express`/`NextApp` | All confirmed `Ready` |
| `PermaweldDailyBackup`/`PermaweldHealthCheck` | Both confirmed `Ready`, unchanged |
| Active business operations | **None found**: zero `ESTABLISHED` connections on ports 3000/4000 (no live browser session), `active_workflows: 0`, `pending_approvals: 0` (via `/api/agent-core/operations/automation-status`), Kill Switch `inactive`. Next internal cron job (`eveningSummary`, 18:00 IST) is 7+ hours away — no conflict. |

---

## Test 1 — next-app

**Expected impact (stated before interrupting)**: next-app is the only
thing a browser ever talks to directly — while down, the web UI is
completely unreachable. Express/FastAPI unaffected (nothing calls into
next-app). No real user was connected (confirmed above).

| Event | Time | Detail |
|---|---|---|
| Outage simulated | `10:58:59` | `taskkill /PID 25344 /F` — confirmed down (port freed, `curl` failed) |
| Real `PermaweldHealthCheck` timer fired **on its own schedule** | `10:59:01` | Not manually triggered — its own 5-minute cadence happened to land 2 seconds after the kill |
| Outage detected | `10:59:05` | `DOWN nextapp: TCP connect failed ... ConnectionRefusedError` |
| Alert + recovery | `10:59:11` | `State change detected (1 service(s)) — alert_sent=True` / `[recovery] schtasks /run /tn "PermaweldNextApp" -> ok` |
| New process started | `10:59:12` | PID `28252` |
| Recovered, confirmed | `10:59:18` | `OK nextapp: TCP connect ok` |

**Recovery time: 19 seconds**, fully automatic — this specific test's
detection-and-recovery was performed by the real, unattended scheduled
task, not a manual script invocation.

**Post-recovery verification**:
- Real content, not just TCP: `GET /login` → `200`.
- Exactly one process on port 3000 (PID `28252`) — no duplicate.
- Express and FastAPI confirmed healthy throughout, never interrupted.
- `PermaweldExpress`/`PermaweldFastAPI` still `Ready`; `PermaweldDailyBackup`
  still `Ready`.

**Verdict: PASS.**

---

## Test 2 — Express

**Expected impact (stated before interrupting)**: next-app's server-side
proxy depends on Express for every `/api/*` call — while down, next-app
itself stays reachable but every data-dependent feature fails. FastAPI
unaffected (nothing calls into it from the browser). Re-confirmed no
active session immediately before this test.

| Event | Time | Detail |
|---|---|---|
| Outage simulated | `11:01:15` | `taskkill /PID 9484 /F` — confirmed down |
| Detection triggered | `11:01:36` | **Manually invoked** the real, unmodified `health_monitor.py` script directly (same code the scheduled task runs) — disclosed here rather than waiting out the real timer's ~3-minute remaining interval |
| Outage detected | `11:01:39` | `DOWN express: unreachable ... ConnectionRefusedError` |
| Alert + recovery | `11:01:43` | `State change detected (1 service(s)) — alert_sent=True` / `[recovery] schtasks /run /tn "PermaweldExpress" -> ok` |
| New process started | `11:01:43` | PID `15056` |
| Recovered, confirmed | ~`11:01:48` | `{"status":"ok"}` |

**Recovery time: 28 seconds.**

**Post-recovery verification**:
- Real routing, not just the static health stub: `GET /api/scheduler/status`
  (no auth) → `401` — proves the full middleware/auth stack is genuinely
  running, not just a health endpoint.
- Exactly one listener on port 4000 (PID `15056`) — no duplicate. Notably
  this new instance has **no** `npm-cli.js` wrapper parent (unlike the
  original manually-started instance) — `task_launch_express.bat`
  deliberately invokes `node.exe` directly, one less process layer than
  before.
- FastAPI and next-app confirmed healthy throughout.
- `PermaweldFastAPI`/`PermaweldDailyBackup` still `Ready`.

**Verdict: PASS.**

---

## Test 3 — FastAPI (the delicate one)

**Expected impact (stated before interrupting)**: Express routes that
proxy to FastAPI (most business-intelligence features) fail; Express's
own static `/health` stays `ok`. next-app unaffected directly. Re-confirmed
no active session immediately before this test.

**Respecting the established process relationship, per the explicit
instruction**: re-verified via Performance Counters immediately before
acting that `22568` is still the parent (stub) and `21692` still its
child (real interpreter, holding `:8000`) — identical to the original
investigation, confirming nothing had drifted. The outage was simulated
with **one atomic tree-kill on the parent PID** (`taskkill /PID 22568 /T
/F`), not an independent kill of either process. Windows' own output
confirms the relationship was respected, not guessed at:
```
SUCCESS: The process with PID 21692 (child process of PID 22568) has been terminated.
SUCCESS: The process with PID 22568 (child process of PID 28272) has been terminated.
```

| Event | Time | Detail |
|---|---|---|
| Outage simulated | `11:03:18` | `taskkill /PID 22568 /T /F` — both PIDs confirmed gone, not one orphaned |
| Detection triggered | `11:03:35` | Manually invoked the real `health_monitor.py` script (same disclosed reasoning as Test 2) |
| Outage detected | `11:03:40` | `DOWN fastapi` **and** `DOWN fastapi_ready` — both checks against the one real process, as expected |
| Alert + recovery | `11:03:43` | `State change detected (3 service(s)) — alert_sent=True` / **`[recovery] schtasks /run /tn "PermaweldFastAPI" -> ok`** — exactly **one** recovery attempt despite two checks being down, live confirmation of the deduplication-by-task-name safeguard (previously only unit-tested) |
| New process pair started | `11:03:44` | `16400` (parent) → `10260` (child, holds `:8000`) |
| Recovered, confirmed | ~`11:03:49` | `/health` → `ok`, `/health/ready` → `READY` (all sub-checks `ok`) |

**Recovery time: 26 seconds.**

**Post-recovery verification**:
- Full readiness check, not just liveness: `/health/ready` → `READY`,
  every component (`customer_identity`, `action_center`, `approval`,
  `rate_limiter`, `claude`) `ok`.
- Exactly 2 python processes total system-wide (the one expected
  stub+child pair) — re-verified via Performance Counters that the new
  pair's relationship (`16400`→`10260`) matches the established pattern
  exactly. No third/stray process.
- Express and next-app confirmed healthy throughout.
- `PermaweldDailyBackup`/`PermaweldHealthCheck` still `Ready`, unaffected.

**Verdict: PASS.**

---

## Final verification (all three services, after all three tests)

```
Express   : {"status":"ok"}
FastAPI   : {"status":"ok"}  /health/ready: {"status":"READY", all checks ok}
next-app  : 200
```

| Task | Status | Last Run Time | Last Result |
|---|---|---|---|
| `PermaweldFastAPI` | Running (it *is* the live service now) | `11:03:43` | `267009` (`SCHED_S_TASK_RUNNING` — expected for an intentionally long-running process, not an error) |
| `PermaweldExpress` | Running | `11:01:43` | `267009` |
| `PermaweldNextApp` | Running | `10:59:11` | `267009` |
| `PermaweldDailyBackup` | Ready, unchanged | `30-09-2026 23:45:03` | `0` |
| `PermaweldHealthCheck` | Ready, unchanged | `11:04:01` (its own real, continuous 5-minute cadence, confirmed still running normally throughout) | `0` |

**Authoritative business data — confirmed unchanged throughout all three
tests** (hashes match the baseline established earlier in this
engagement exactly):
```
sales_data.xlsx:  2ec2231172aee0eef4813dd77241928a92bcaeaffef97576ccc354102ded3ec0
stock_data.xlsx:  ac0ee4acf2d50142af7a35fc791134eade601a04179dbeec5e0aeff4711f3d55
```

**No duplicate service instance existed at any point** — verified
explicitly after each test (exactly one listener per port; FastAPI's
process count checked system-wide, not just by port).

## Summary table

| Service | Result | Recovery time | Detection method |
|---|---|---|---|
| next-app | **PASS** | 19s | Real, unattended `PermaweldHealthCheck` schedule |
| Express | **PASS** | 28s | Manually invoked the real `health_monitor.py` script |
| FastAPI | **PASS** | 26s | Manually invoked the real `health_monitor.py` script |

**A note on "manually invoked" vs. waiting for the real timer**: Test 1
happened to be caught by the real, fully-unattended 5-minute schedule by
coincidental timing. Tests 2 and 3 would have taken up to ~5 minutes
longer to be caught the same way; rather than wait out that interval
twice, I ran the identical, unmodified `health_monitor.py` script
directly — the exact same code, same detection logic, same `schtasks
/run` call, the same thing `PermaweldHealthCheck` would have done
automatically a few minutes later. Recovery in all three cases happened
through the real, intended mechanism (detection → alert → `schtasks
/run` → genuinely new process) — nothing was faked, mocked, or
shortcut; only *when* the script ran was operator-controlled for two of
the three tests. This is disclosed plainly rather than presented as
"fully unattended" for all three.

## What this proves, and what it doesn't

**Proves**: the active-recovery mechanism (`HEALTH_MONITOR_ACTIVE_RECOVERY_REPORT.md`)
works end-to-end against real crashes of all three real services,
including the one case (FastAPI) with the process-relationship
complexity that caused the original incident this whole engagement
traces back to — handled correctly this time via a single atomic
tree-kill and full recovery with no orphaned process. The deduplication
safeguard (FastAPI's two checks → one recovery attempt) is now
confirmed live, not just in a unit test.

**Does not prove**: behavior on logoff/reboot (the already-disclosed
Phase A trade-off — these tasks require an active session, unchanged by
this test), behavior under a genuinely unlaunchable action (e.g. a
corrupted `.bat` file), or recovery from a *sustained* crash loop beyond
one cycle. None of these were in scope for this test and none were
attempted.

## What was explicitly NOT done, per your instructions

- TLS/HTTPS was not touched.
- No production environment variable was changed.
- No database or business file was modified (confirmed via hash check).
- The backup and health-monitor tasks were never disabled.
- No test proceeded past a failure point (none failed, so this was never invoked).

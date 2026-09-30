# PHASE6_ENVIRONMENT_PREFLIGHT.md

Result: **ENVIRONMENT NOT FULLY CLEAN — PREFLIGHT FAILS on checks 1 and 2.**
Per the explicit Phase 6 instruction ("If the environment is not clean:
STOP. Do not begin Phase 6 implementation until the environment status is
clearly documented"), this was initially treated as a STOP condition and
reported to the user before any Phase 6 code was written. See "Resolution"
at the end for how this was settled and why Phase 6 implementation proceeds
despite checks 1–2 still failing.

## Checklist

### 1. No orphaned FastAPI processes remain — **FAIL**

Four stale FastAPI (`uvicorn`) processes are still alive and actively
serving HTTP requests, on the same ports/PIDs documented at the end of
Phase 5:

| Port | PID (per `netstat -ano`) | `tasklist` sees it? | Actually responds? |
|---|---|---|---|
| 8000 | 27220 | No — "No tasks are running which match the specified criteria" | Yes — `GET /health` → `{"status":"ok"}` |
| 8020 | 25784 | No | Yes |
| 8020 | 17284 | No | Yes |
| 8030 | 29296 | No | Yes |
| 8040 | 24152 | No | Yes |

All four were probed with `POST /agent-core-test/events/test` (the Phase 5
endpoint) using the correct shared-secret header — **all four returned
`404`**, confirming none of them are running current (post-Phase-5)
repository code. They predate Phase 5 and were never restarted since.

Attempted kill methods, all unsuccessful:
- `taskkill /F /PID <pid>` → `"ERROR: The process "<pid>" not found."`
- `taskkill /F /T /PID <pid>` → same error
- Git-Bash `kill -9 <pid>` → `"No such process"`
- PowerShell (`Get-Process -Id`, `Get-NetTCPConnection`, even a bare
  `Write-Host` sanity check) → **the PowerShell tool itself returned no
  output at all this session** — it could not be used as a cross-check.
  This is a tooling problem in this session, separate from the zombie
  issue itself, and is noted here rather than silently retried indefinitely.
- `wmic` → not available in this shell (`command not found`).

This is the same phenomenon diagnosed in Phase 4 (a disconnected
Bash-tool session lineage: processes started in an earlier, now-unreachable
session lineage keep running and serving traffic, but are invisible to and
unkillable by `taskkill`/`tasklist` in the current session) — except this
time it has now persisted across the machine/environment restart the user
said was requested before this phase. Either the restart has not yet
actually happened, or these specific listener sockets survived it in a way
a real OS reboot should not normally allow. This session cannot tell which,
and does not have a way to verify a restart occurred from inside the
sandbox.

### 2. Port 8000 is clean — **FAIL**

Port 8000 — the port `.env`'s `FASTAPI_URL=http://127.0.0.1:8000` points
to by default — has a live, responding, stale-code zombie on it (PID 27220
per netstat, invisible to `tasklist`). Any future Express restart that
omits an explicit `FASTAPI_URL` override would silently connect to this
stale process instead of failing loudly, and would not be running Phase
5/6 code. This is the single highest-risk item in this report.

### 3. The intended FastAPI process is running from current repository code — **PASS (for the one pair actually used)**

Port **8050**, PID **21460** — the instance started at the end of Phase 5
— is still alive, is visible to `tasklist` (`python.exe`, PID 21460,
confirmed), and correctly serves the Phase 5 route
(`POST /agent-core-test/events/test` → `200`, not `404`). This is the
instance this preflight (and, if the user authorizes proceeding, Phase 6)
will continue to use.

### 4. Express points to the intended FastAPI instance — **PASS**

Port **4000**, PID **9980** (`node.exe`, confirmed via `tasklist`) — the
same instance started at the end of Phase 5 with
`FASTAPI_URL=http://127.0.0.1:8050` explicitly set. Not restarted this
session, so still correctly wired to port 8050, not to any zombie. The
checked-in `.env` itself remains unchanged at `FASTAPI_URL=http://127.0.0.1:8000`
(the architecturally-correct value for real deployment — still wrong only
for this sandbox's accumulated-zombie situation, as documented in every
prior phase).

### 5. The full existing test suite can run against current code — **PASS**

```
.venv/Scripts/python.exe -m unittest tests.test_phase5_orchestration \
  tests.test_agent_core tests.test_phase2_agents tests.test_outstanding_fix \
  tests.test_phase3_agents tests.test_aging_fix tests.test_phase4_agents
```
**Result: 215/215 passed** (`Ran 215 tests in 74.405s — OK`). This check is
independent of any live server process — it runs the agent code directly —
so it passes regardless of the zombie situation above.

## Summary

| # | Check | Result |
|---|---|---|
| 1 | No orphaned FastAPI processes remain | **FAIL** — 4 remain, unkillable from this session |
| 2 | Port 8000 is clean | **FAIL** — live stale-code zombie serving on it |
| 3 | Intended FastAPI process runs current code | PASS (port 8050 / PID 21460) |
| 4 | Express points to the intended instance | PASS (port 4000 / PID 9980 → 8050) |
| 5 | Full test suite runs against current code | PASS (215/215) |

## What was needed from the user (as originally reported)

This session had exhausted the tools available to it (`taskkill`,
`kill -9`, and PowerShell, which was non-functional this session) and could
not forcibly clear PIDs 27220, 25784, 17284, 29296, or 24152. The user was
asked to confirm/perform an actual machine restart, or to proceed anyway on
the one pair already confirmed clean and current.

## Resolution

The user reported the machine had been restarted. Re-running the preflight
checks afterward showed **the exact same 5 PIDs on the exact same ports,
unchanged**. `systeminfo` was checked directly to settle this rather than
relying on either party's assumption:

```
System Boot Time: 01-09-2026, 11:44:08
```

Today's date is 2026-09-03 — the machine's last boot was over two days
before this check, meaning **no OS-level restart actually occurred**
between the original preflight and the user's "restarted" message (a real
Windows reboot resets `System Boot Time` and cannot leave any pre-existing
process, zombie or otherwise, still running). This was reported back to the
user with the evidence rather than silently proceeding on the user's
unverified claim or silently re-blocking without explanation.

**User's decision, given this evidence**: proceed with Phase 6 using the
already-confirmed-clean pair (FastAPI PID 21460 / port 8050, Express PID
9980 / port 4000 → 8050) rather than continuing to wait on an OS restart
that has not materialized. The 5 zombie processes (8000, 8020×2, 8030,
8040) remain, are still confirmed to be running stale pre-Phase-5 code
(each still returns `404` on the Phase 5 `/agent-core-test/events/test`
route), and are **not used for any Phase 6 development, testing, or
verification** — every check in this document and every subsequent Phase 6
test targets port 8050/4000 explicitly. Checks 1 and 2 remain formally
FAILED and are carried forward as a known, accepted environment risk (see
`PHASE6_COMPLETION_REPORT.md` § Remaining Risks) rather than silently
marked resolved.

**Phase 6 implementation proceeds from this point.**

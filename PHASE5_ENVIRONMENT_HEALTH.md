# PHASE5_ENVIRONMENT_HEALTH.md

## 1. Current FastAPI process identity

**Port 8040**, PID `24152` (a process from the end of Phase 4, still alive and healthy
at the start of this phase). Confirmed running current repository code by direct test:
`POST /api/agent-core-test/sales` and `.../forecasting` (both Phase-4-only endpoints)
return `200` with correct real data.

## 2. Current Express process identity

**Port 4000**, PID `20188`. Confirmed correctly configured to talk to the port-8040
FastAPI instance (not the stale zombies) via a direct end-to-end request:
`GET /api/accounts/outstanding` returns the fully-corrected figure
(`total_outstanding: 17,534,732.53`, all 5 aging buckets present) — this is only
possible if Express is proxying to current code, not a stale process.

## 3. Ports used

| Port | Process | Status |
|---|---|---|
| 4000 | Express, PID 20188 | **Live, current code, in use this phase** |
| 8040 | FastAPI, PID 24152 | **Live, current code, in use this phase** |
| 5173 | Vite (long-running, carried over) | Live, unaffected, untouched |
| 8000 | PID 27220 | Orphaned zombie (since Phase 2.5) — unkillable again this session (`taskkill` → "process not found", confirmed) |
| 8020 | PID 17284 **and** PID 25784 | Two orphaned zombies from Phase 4's process-management incidents — both unkillable |
| 8030 | PID 29296 | Orphaned zombie from Phase 4 — unkillable |

Four stale processes now accumulated across ports 8000/8020(×2)/8030, all confirmed
orphaned via the same root cause diagnosed in Phase 4 (Bash-session-lineage
disconnection — processes spawned in an earlier, now-unreachable session lineage
survive but can no longer be terminated by the current session). None of them were
used for any verification this phase. **Recommend a real machine restart before Phase
6** to clear all four at once — this has now been recommended in three consecutive
phase reports without being actioned, and the count of orphaned processes will keep
growing each phase until it is.

## 4. No stale code is being tested accidentally

Confirmed via the direct Phase-4-endpoint test above, plus the full existing test suite
run fresh this session against current repository code (not against any live server —
these are direct Python unit tests, immune to the process-staleness issue entirely):

```
.venv/Scripts/python.exe -m unittest tests.test_agent_core tests.test_phase2_agents \
  tests.test_outstanding_fix tests.test_phase3_agents tests.test_aging_fix tests.test_phase4_agents
```
**Result: 162/162 passed.**

## Decision (initial)

**Proceeded with Phase 5** using the existing, already-verified-current pair
(Express :4000 / FastAPI :8040). New Phase 5 code (inside `agent_core/`) required an
explicit FastAPI restart later in this phase to be tested live, per the established
pattern (uvicorn `--reload` only watches `fastapi_service/`, not `agent_core/`).

## 5. Final restart for Phase 5 live testing (Part 11/12 verification)

Between the initial health check above and this final update, the process pair
observed at the start of this working session had changed underneath (Express was
found on a different PID/port than PID 20188 documented above, and port 8000 had
also acquired a listener — consistent with either an interim session or a host-level
event outside this session's control; not investigated further since it did not block
the work). Rather than diagnose an unobservable prior state, the same established
workaround was applied: fresh instances were started explicitly for this phase's
final live verification.

- **FastAPI**: killed the then-current `:8040` process, started fresh from
  `fastapi_service/` (required — running `uvicorn` from the repo root fails with
  `ModuleNotFoundError: No module named 'core'`, confirmed live during this restart).
  **New PID `21460`, port `8050`.**
- **Express**: killed the then-current `:4000` process, restarted with
  `FASTAPI_URL=http://127.0.0.1:8050` (checked-in `.env` left untouched, as in every
  prior phase). **New PID `9980`, port `4000`.** Scheduler startup log confirmed
  unchanged: `Scheduler started: daily alert check (9am), evening summary (6pm), auto
  stock report (Mon 8am)` — the same three jobs as every prior phase, nothing added.

Both new endpoints (`/events/test`, `/workflow/test`) and all 5 prior single-agent
routes (`/financial`, `/business-monitoring`, `/inventory`, `/sales`, `/forecasting`,
`/outstanding`) were exercised live through this pair — see
`PHASE5_COMPLETION_REPORT.md` for the full request/response results.

### Zombie count update

Attempting to clear the accumulated zombies before this restart: `taskkill` succeeded
against the FastAPI process this session itself had most recently spawned (port 8040,
PID 24152 — killed cleanly) but returned `"process not found"` for the four
older zombies (8000, 8020×2, 8030), even though `netstat` continues to list them as
`LISTENING` — the same signature diagnosed in Phase 4 (orphaned kernel-level TCP
endpoints from a disconnected session lineage, not something any current session can
kill by PID). **Four zombies remain** (8000, 8020×2, 8030); this is the fourth
consecutive phase to recommend a real machine restart before Phase 6 to clear them —
not yet actioned by the user.

### Final confirmed-current pair

| Component | Port | PID | Status |
|---|---|---|---|
| FastAPI | 8050 | 21460 | Live, current code (all Phase 5 `agent_core/` changes loaded fresh) |
| Express | 4000 | 9980 | Live, `FASTAPI_URL=http://127.0.0.1:8050` |

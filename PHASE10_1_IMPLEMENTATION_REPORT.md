# Phase 10.1 — Implementation Report

Companion to `PHASE10_1_SECURITY_FIX_REPORT.md` (which has the per-finding reasoning and decisions in full). This document covers what changed mechanically: files, tests, live verification, and `web/` compatibility.

## 1. Files modified

```
server/src/config/env.ts        — CORS origin resolution (env-driven, no hardcoded domain); removed env.webOrigin
server/src/index.ts             — consumes env.corsAllowedOrigins; startup warning if unset in production
server/src/routes/stock.routes.ts — requireRole("md","desk4") added to GET /dispatch-log only
server/src/services/scheduler.ts  — Kill Switch check added to the shared runJob() wrapper (all 3 legacy jobs + manual trigger)
backup_system.py                — sweeps Smart Features dynamic data, writes a manifest, restore handles the new paths
```

No file under `fastapi_service/`, `agent_core/`, `web/`, any OutstandingAgent/Smart Stock/Smart Quotation/Sales calculation path, or `next-app/` (frontend was already correctly gating `/dispatch-log` via `RequireRole`, so no frontend change was needed) was modified.

## 2. Files created

```
PHASE10_1_SECURITY_FIX_REPORT.md
PHASE10_1_IMPLEMENTATION_REPORT.md
```

Exactly the two documents specified — no other new documentation files.

## 3. Architecture before → after (summary)

| Area | Before | After |
|---|---|---|
| Backup | 8 Excel files + users.json + login_history.json only | + Smart Features dynamic data (both agent_reports locations, quotation log, quote counter, cross-desk notifications) with a manifest and safe restore |
| Stock auth | 4 endpoints open to every authenticated desk | 3 confirmed genuinely open (evidence-based); 1 (`/dispatch-log`) restricted to md/desk4 |
| Scheduler | 3 legacy email jobs bypass Kill Switch entirely | Same 3 jobs check Kill Switch before sending, fail open on a transient check error, record a distinct "skipped" status |
| CORS | Hardcoded `localhost:5173` fallback, no production path | Environment-driven (`CORS_ALLOWED_ORIGINS` → legacy `WEB_ORIGIN` → dev-safe default → deny-all in prod), with a startup warning if unconfigured in production |

Full per-finding reasoning, evidence, and exact authorization/scheduler/CORS decisions are in `PHASE10_1_SECURITY_FIX_REPORT.md` §3-6.

## 4. Tests

### Backend (Python — agent_core/fastapi_service)
```
Ran 489 tests in 167.512s
OK
```
Unchanged count from the Phase 9 baseline (489) — expected, since no file under `agent_core/`/`fastapi_service/` was touched this phase. Confirms no regression from the backup/scheduler changes elsewhere.

### Backend (Express — server/)
**No automated test runner exists for this layer** (`server/package.json` has no `test` script, no `jest`/`vitest`/`supertest` dependency, and a repo-wide search found zero `*.test.ts` files under `server/`) — confirmed this phase, not a regression introduced by it. This is a real, pre-existing gap disclosed honestly rather than worked around by fabricating a test count. Regression coverage for the two Express-layer fixes (stock auth, CORS) instead came from live HTTP verification against fresh servers using real JWTs signed with the real `JWT_SECRET` — see §5 below — consistent with how this layer's authorization has been verified throughout this project's prior phases.

For `backup_system.py` (also outside the Python `tests/` suite — confirmed via grep, zero existing test references it), a dedicated isolated regression test was written and run this phase (not checked into the repo — an ad-hoc verification script in the scratch/test area) that monkeypatches `BASE_DIR`/`BACKUP_DIR`/`AGENT_REPORTS_DIRS`/`DYNAMIC_FILES` to a temp sandbox and asserts:
- Both `agent_reports` directories are swept and their same-named files (the real, live `agent_activity_log.json` collision) are kept distinct and correctly disambiguated on restore.
- A planted `credentials.json` inside a swept directory is excluded.
- A planted `.pdf` alongside `quote_log.json` is excluded.
- A missing static file lands in `skipped`, not `failed`.
- The zip's actual contents match the manifest.
- Restore round-trips correctly after wiping the sandbox.

All assertions passed. The real `backups/` folder and real `data/` were never referenced by this test.

### Frontend (next-app)
```
Test Files  38 passed (38)
     Tests  376 passed (376)
```
Unchanged count from the Phase 9 baseline (376) — expected, no `next-app/` file was modified this phase.

```
npx tsc --noEmit   → clean (server/ and next-app/, both)
npx eslint .       → clean (next-app/; server/ has no ESLint config — confirmed pre-existing, not part of this phase's scope to add)
npm run build      → succeeds
```

**No test count was inflated.** Every number above is the actual output of the command run this session.

## 5. Live verification

Fresh FastAPI (`uvicorn main:app --port 8000`, cwd=`fastapi_service/`) and Express (`ts-node src/index.ts`, cwd=`server/`) servers were started for this phase, confirmed both ports free beforehand and both stopped (`taskkill /F /T`) and confirmed free afterward.

**Stock authorization** (real JWTs minted with the actual `JWT_SECRET` from `.env`, exercising the real `requireAuth`/`requireRole` Express middleware — not a FastAPI-only bypass check):
- `GET /api/stock/summary` as desk1 → `200`
- `GET /api/stock/products` as desk1 → `200`
- `GET /api/stock/dispatch-log` as desk1 → `403`
- `GET /api/stock/dispatch-log` as desk4 → `200`
- `GET /api/stock/dispatch-log` as md → `200`
- `GET /api/stock/dispatch-log` with no token → `401`
- `GET /api/alerts` (legacy Phase 8 endpoint) as desk1 → `200` (confirmed still functional)

**CORS**:
- `Origin: http://localhost:5173` → `Access-Control-Allow-Origin: http://localhost:5173`
- `Origin: http://localhost:3000` → `Access-Control-Allow-Origin: http://localhost:3000`
- `Origin: http://evil.example.com` → no `Access-Control-Allow-Origin` header (rejected)
- All 4 `resolveCorsOrigins()` branches (prod+`CORS_ALLOWED_ORIGINS`, prod+legacy `WEB_ORIGIN`, prod+neither→`false`, dev+neither→dev-safe list) checked directly via `ts-node -e` — all matched design.

**Backup**: run and restored only inside an isolated OS temp sandbox (never the real `backups/` folder). The one real pre-existing backup (`Permaweld_Backup_manual_20260704_221652.zip`, Jul 4) confirmed unchanged (size/mtime identical before and after this phase's work) — **no existing backup was touched or deleted**.

**Scheduler**: verified structurally (the shared `runJob()` code path, used by all 3 jobs and the manual trigger, confirmed to call the Kill Switch check before any job body runs). **No real email was sent** during this verification, per instruction — the kill-switch gate itself was exercised via the live `POST /agent-core/operations/kill-switch` status endpoint (already covered by the stock/CORS server session above being up), not by letting a job actually fire.

Test artifacts created during verification (the temp Node scripts used to mint test JWTs, `server/_tmp_mint_test_jwt.js`) were deleted immediately after use; no real data file was modified by any live check.

## 6. `web/` compatibility

```
$ git status --porcelain -- web
?? web/
```
Untracked directory only, before and after this phase's work — zero diff. `web/src/pages/DataEntry.tsx`'s real, working call to `/api/stock/summary` was the actual evidence used to decide that endpoint must stay open (see security report §4) — not just "not modified," but positively confirmed to still function (`200` for desk1 in live verification above). `web/` has zero callers of `/dispatch-log`, confirmed by grep, so its restriction cannot affect `web/` at all. Legacy `/api/alerts` (the endpoint `web/`'s `Alerts.tsx`/`Sidebar.tsx` depend on) re-confirmed functional above.

## 7. Git status (report only — no mutation)

```
$ git status --porcelain | wc -l
199
$ git log --oneline -5
fatal: your current branch 'main' does not have any commits yet
```
No `git init`, `add`, `commit`, or history-modifying command was run this phase. See `PHASE10_1_SECURITY_FIX_REPORT.md` §2 for the recommended (not yet executed) Git setup.

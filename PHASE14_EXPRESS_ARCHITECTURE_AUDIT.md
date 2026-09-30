# Phase 14 — Express Server Architecture Audit

## Current structure (before this phase)

`server/src/index.ts` did three things in one file: built the Express `app` object (middleware + all 39 route mounts), called `app.listen()`, and started 3 real cron schedulers inside the `listen()` callback. Confirmed (Phase 13) that importing this file for any reason — including a test — would bind a real port and start real cron schedulers as a side effect, making it unsafe to import directly.

## The 5 required questions, answered

1. **Would this improve testability?** Yes. A test could import the app object directly and exercise the REAL middleware stack (helmet, CORS, rate limiters, cookie parsing) together with real routes via `supertest`, instead of only testing individual routers in isolation (Phase 13's approach, which never exercised the app's actual middleware chain around them).
2. **Would it change production behavior?** Not if every line is moved verbatim, in the same order, into the new file, and `index.ts` still calls `app.listen()` with the identical callback. Verified this is achievable exactly — see Implementation below.
3. **Would schedulers accidentally run twice?** No, as long as the scheduler-start calls stay exclusively inside `index.ts`'s `listen()` callback and are never duplicated into the new app-building file. Verified this is the only place they're called both before and after the split.
4. **Would imports break?** No. All 39 route files' own internal imports are relative to their own location under `src/routes/`, unaffected by which top-level file does the importing. The new app-building file lives in the same directory (`src/`) as the old `index.ts`, so every `./routes/...`, `./middleware/...`, `./config/...` import path used inside it is unchanged.
5. **Would environment initialization change?** No. `config/env.ts`'s module-level `required()` calls (which throw if `JWT_SECRET`/`JWT_REFRESH_SECRET`/`FASTAPI_SHARED_SECRET` are unset) run on first import of that module, which happens the same way and at the same relative point in the dependency graph regardless of whether `env` is imported from the new app-building file or the old single-file `index.ts`.

All 5 checks passed. Per the Safe Refactor Rule (production behavior identical, schedulers never start on app import, server startup unchanged, no routes disappear, no middleware behavior changes), the separation was implemented.

## What was implemented

- **`server/src/app.ts`** (new): Express app creation, all middleware (`helmet`, CORS, `express.json()`, `cookieParser()`, both rate limiters), the `/health` route, all 39 `app.use("/api/...", ...)` route mounts, and the error handler — copied verbatim from the old `index.ts`, same order. Exports `app` as the default export. **Zero side effects on import** — no `listen()`, no scheduler start.
- **`server/src/index.ts`** (rewritten, now 25 lines instead of 127): imports `app` from `./app`, imports the 3 scheduler-start functions and `env`, and does only `app.listen(env.serverPort, () => { ...same console.log...; startScheduler(); startSnapshotScheduler(); startAlertObservationScheduler(); })`.

## Verification performed

- **Static**: `npx tsc -p .` compiles cleanly after the split.
- **Import safety**: a throwaway script imported `app.ts` directly and waited 2 seconds — confirmed zero scheduler-start log lines printed, and confirmed via `netstat` that no port was bound. This is the exact scenario Phase 13 flagged as unsafe with the old single-file `index.ts`; it is now safe.
- **Production behavior, live**: started the real server via `ts-node src/index.ts` (the actual entrypoint, unchanged usage) — startup log is byte-identical to the pre-split version (`Express API listening on http://localhost:4000`, then all 3 scheduler-start log lines in the same order). Re-ran the exact same live 401/403/200/CORS checks from Phase 12/13 (`/api/stock/dispatch-log` as desk1/md/no-auth, `/api/alerts` as desk1, CORS preflight for `localhost:5173`) — every result was identical to before the split.

No production behavior changed. See `PHASE14_IMPLEMENTATION_REPORT.md` for the full file list and `PHASE14_EXPRESS_INTEGRATION_TEST_REPORT.md` for what this split then enabled.

# Phase 14 — Express Integration Test Report

Enabled by the `app.ts`/`index.ts` split (see `PHASE14_EXPRESS_ARCHITECTURE_AUDIT.md`). These tests exercise the REAL, full Express app — the actual middleware stack (helmet, CORS, both rate limiters, cookie parsing, error handler) together with real routes — via `supertest`, importing `src/app.ts` directly. `src/index.ts` is never imported by any test. `pyClient` is mocked at the network boundary in every file; no test sends a real email, writes to Tally, modifies a business record, or creates a user.

## New test files

### `tests/app.integration.test.ts` (16 tests)

- **Authentication**: missing token → 401 (`{"error":"Missing bearer token"}`); invalid token → 401; valid real signed token → 200; `/health` requires no auth.
- **Authorization**: `/api/stock/dispatch-log` — unauthorized role → 403, authorized role (md) → 200.
- **Legacy `/api/alerts`**: 200 for an authenticated desk role, confirmed the real role is forwarded to `pyClient.get("/alerts", { role })`.
- **MD Daily Briefing send**: non-md → 403 (no proxy call made); invalid body → 400 (no proxy call made); valid md request → 200, proxied correctly through the full stack.
- **Smart Feature proxy routes**: `/api/stock-intelligence/current` and `/api/outstanding-intelligence/current` — full 401/403/200 sequences.
- **Error handling**: a rejected `pyClient` call surfaces as a safe 500 with a plain `{error}` body, never a raw stack trace; a validation failure returns 400 without ever reaching `pyClient`; a nonexistent route returns 404, not a crash.
- **Rate limiting**: confirms the global 120/min limiter is genuinely mounted in front of `/api` (checks the real `x-ratelimit-limit`/`x-ratelimit-remaining` response headers) without exhausting the real limit (too slow, and unnecessary to prove it's wired up).

### `tests/app.cors.test.ts` (5 tests)

End-to-end CORS behavior through the real `cors` middleware (not just the resolved config value, which Phase 13's `config.env.test.ts` already covers): an allowed production origin gets `Access-Control-Allow-Origin`; a disallowed production origin gets no such header; production with nothing configured denies every cross-origin request; the dev-safe defaults (`localhost:5173`, `localhost:3000`) work in development; the legacy `WEB_ORIGIN` variable is honored when `CORS_ALLOWED_ORIGINS` is unset.

## Security-critical routes covered by these new tests

- Authentication boundary (`requireAuth`), now exercised through the real app, not just the isolated middleware function.
- `/api/stock/dispatch-log` authorization (Phase 10.1's own fix), now exercised through the real app.
- `/api/notifications/send-daily-briefing` authorization and validation (Phase 12's feature), now exercised through the real app.
- Two Smart Feature proxy routes (`stock-intelligence`, `outstanding-intelligence`) as representative examples of the ~31 thin-proxy route files.
- CORS, end to end, for the first time (Phase 10.1's fix was previously only spot-checked live or unit-tested at the config level).

## What remains out of scope for this pass

The remaining ~29 thin-proxy route files were not individually integration-tested — the audit (Phase 13) found these share the same "auth → role check → forward to FastAPI → return as-is" pattern already exercised by the `stock-intelligence`/`outstanding-intelligence` examples above. Testing every one individually was judged low-value relative to effort and was not attempted, consistent with the explicit instruction not to test destructive routes and to focus on Priority A.

## Combined Express test totals

Phase 13's 34 tests (7 files, per-router mounting) + Phase 14's 21 new full-app integration tests (2 files) + 3 new `requireMd` unit tests + 3 new cache tests + 7 new scheduler-lock tests = **68 Express tests total**, across 11 files. See `PHASE14_TEST_REPORT.md` for the full breakdown and other layers' totals.

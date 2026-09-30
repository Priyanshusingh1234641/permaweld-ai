# Phase 13 — Express Server Test Infrastructure Audit

Audit only in this section — see `PHASE13_IMPLEMENTATION_REPORT.md` for what was actually built based on this audit's conclusions.

## Current state (confirmed, not assumed)

`server/package.json` scripts: `dev` (nodemon+ts-node), `build` (`tsc -p .`), `start` (`node dist/index.js`), `migrate-users`. Dependencies: axios, bcrypt, cookie-parser, cors, dotenv, express, express-rate-limit, helmet, jsonwebtoken, multer, node-cron, zod. DevDependencies: only `@types/*` packages, nodemon, ts-node, typescript. **Zero test framework anywhere** — confirmed by grep and by re-inspecting the file directly. **Zero `*.test.ts`/`*.spec.ts` files** under `server/` — confirmed by directory search. This reconfirms the Phase 10.1 finding.

`server/tsconfig.json`: `target: ES2022`, `module: commonjs`, `moduleResolution: node`, `strict: true`, `esModuleInterop: true`, `resolveJsonModule: true` — a plain TS-to-CommonJS setup, nothing that constrains test-framework choice.

Structure: 39 files under `src/routes/`, 3 under `src/middleware/` (`auth.ts`, `errorHandler.ts`, `validate.ts`), 6 under `src/services/`.

## Critical structural finding

`server/src/index.ts` builds the app and calls `app.listen(...)` **at top-level module scope**, with no `export` of `app` and no `require.main === module` guard, and its listen callback starts three real cron schedulers (including Kill-Switch-gated jobs on real timers). **This file must never be imported by a test** — doing so would bind a real port and start real schedulers as a side effect of import. Every test must instead exercise individual middleware functions or individual routers mounted into a fresh, test-local Express app.

## Middleware and route review

- **`middleware/auth.ts`** (`requireAuth`, `requireRole`) — plain `(req, res, next)` functions, directly unit-testable with synthetic req/res objects, no Express app needed.
- **`middleware/validate.ts`** (`validate(schema, source)`) — wraps Zod `safeParse`, same: pure and directly testable.
- **`config/env.ts`**'s `resolveCorsOrigins()` (Phase 10.1) — a pure function of `process.env`, testable with zero Express dependency. Was manually spot-checked once via `ts-node -e` in Phase 10.1 but never locked into a regression test until now.
- **`index.ts`** — see structural finding above.
- **`routes/stock.routes.ts`** — confirmed current: `/dispatch-log` still `requireRole("md","desk4")` (Phase 10.1), `/summary`/`/products` still open, `/dispatch` still `requireRole("md","desk4")`.
- **`routes/alerts.routes.ts`** — `requireAuth` only; role-based filtering happens in FastAPI, but Express does its own real, non-trivial job: **role-scoping the cache key** (`alerts:all:${role}`) — the code's own comment explicitly warns this exact bug class ("an un-scoped cache would otherwise serve one role's filtered response to a different role").
- **`services/scheduler.ts`** — unchanged since Phase 10.1. `runJobNow(name)` and `getSchedulerStatus()` are directly callable without a real cron tick, letting the Kill-Switch-gated `runJob()` wrapper be exercised deterministically.
- **`routes/notifications.routes.ts`** — confirmed current including Phase 12's `/send-daily-briefing` (`requireRole("md")`, `validate(dailyBriefingSchema)`, thin proxy). The Kill-Switch check itself lives in FastAPI, not Express — Express's own testable surface here is auth+role+validation only.
- **`services/cache.ts`** — a real in-memory `Map` singleton (`getOrSet`/`invalidate`), directly testable; note for test-writing that the module-level store persists across cases in the same process, so tests should use unique keys.
- **`services/pyClient.ts`** — exported as a **plain object of functions**, not a class instance — trivially mockable via module mocking or per-method spies.

## Answers to the audit questions

1. **Does a test framework already partially exist?** No — reconfirmed.
2. **Security-critical routes**: `middleware/auth.ts` (the entire authorization boundary), `routes/stock.routes.ts`'s `/dispatch-log` (Phase 10.1's own fix), `routes/notifications.routes.ts` (md-only external-send gate), `routes/alerts.routes.ts` (role-scoped cache, not the filtering itself).
3. **Complex-beyond-proxy**: `alerts.routes.ts` (cache scoping), `services/scheduler.ts` (Kill-Switch gate + status tracking), `services/cache.ts`.
4. **Thin proxies**: the large majority of the 39 route files — auth/role check, then forward to FastAPI, return as-is.
5. **Testable without a real DB/Excel/FastAPI**: all of `middleware/`, `config/env.ts`, `services/cache.ts`, `services/scheduler.ts` (via `runJobNow` + a mocked `pyClient`).
6. **Can integration tests mock `pyClient`?** Yes — its plain-object export shape makes route-level tests fully mockable: mount a route file's own exported `Router()` into a throwaway `express()` instance created inside the test (never importing `index.ts`), mock `pyClient`, and use `supertest` to assert 401/403/200 against just that isolated router.

## Framework recommendation: Vitest + Supertest

- **Vitest**: already the team's tool of choice (`next-app/` uses it), needs no extra transform configuration against this project's plain `tsc` setup, esbuild-based (fast), and interacts with nothing in the production `build`/`start` scripts — pure devDependency.
- **Supertest** (+ `@types/supertest`): only needed for the router-mounting integration-style tests; the pure middleware unit tests need nothing but Vitest itself.
- **Rejected**: Jest (needs extra transform config for no material benefit here); Node's built-in `node:test` (zero new dependency, but less ergonomic and inconsistent with the tooling already used elsewhere in this project — the marginal cost of adding Vitest is low and consistency has real value).

New devDependencies needed: `vitest`, `supertest`, `@types/supertest`.

## Priority A test candidates (first slice — not exhaustive, no other route files attempted this phase)

1. `requireAuth` — missing token → 401; malformed/expired token → 401; valid token → `req.user` set, `next()` called.
2. `requireRole` — role outside the allowed list → 403; role inside → `next()`.
3. `validate` — invalid body → 400 with `issues`; valid body → parsed data attached, `next()` called.
4. `resolveCorsOrigins()` — all 4 branches, via env var manipulation.
5. `stock.routes.ts` `/dispatch-log` — mount the real router + mock `pyClient`, assert 401/403/200.
6. `alerts.routes.ts` cache scoping — mock `pyClient.get` to return distinct per-role payloads, hit the route as two roles, assert no cross-role cache leak.
7. `scheduler.ts` Kill-Switch gate — `runJobNow(...)` with `pyClient` mocked: kill-switch-active → "skipped" status and zero send call; kill-switch-inactive → job runs; kill-switch check itself throwing → fails open (job still runs, per the Phase 10.1 design).
8. `notifications.routes.ts` `/send-daily-briefing` — desk1 → 403, malformed email → 400, valid md request → `pyClient.post` called with the expected path/body (mocked, never real).

This slice needs no change to `index.ts` or any other production file. See `PHASE13_IMPLEMENTATION_REPORT.md` for what was actually implemented from this list.

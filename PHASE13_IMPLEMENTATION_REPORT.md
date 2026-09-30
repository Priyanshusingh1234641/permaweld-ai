# Phase 13 — Implementation Report

Three tracks: Customer Identity Foundation, Business Rules Audit, Express Test Infrastructure. Companion documents: `PHASE13_CUSTOMER_IDENTITY_AUDIT.md`, `PHASE13_CUSTOMER_IDENTITY_ARCHITECTURE.md`, `PHASE13_BUSINESS_RULES_AUDIT.md`, `PHASE13_MD_DECISION_QUESTIONS.md`, `PHASE13_EXPRESS_TEST_AUDIT.md`, `PHASE13_TEST_REPORT.md`, `PHASE13_KNOWN_LIMITATIONS.md`.

## Track A — Customer Identity Foundation: audited, not implemented

A complete audit of all 9 customer-touching data sources (Sales, Quotations, Billing, Outstanding, Tenders, Visits, Client Lookup, Data Entry, Tally) found **no source anywhere carries a stable, non-name unique customer identifier**. GST exists as a field in exactly one source (Quotations) and is populated in only 36% of real records there; no source has email or phone. Real matching evidence was found and classified across all 4 required categories (SAFE/POSSIBLE/AMBIGUOUS/UNSAFE) — critically, real UNSAFE matches (parent company vs. branch, the same pattern class as Phase 12's fixed over-merge bug) were found sitting in the exact same surface pattern as genuine SAFE matches, proving no name-based heuristic can reliably distinguish them.

All 5 required options (A-E) were evaluated in `PHASE13_CUSTOMER_IDENTITY_ARCHITECTURE.md`. **Decision: Option E (do not implement cross-source identity matching) for this phase.** Options C/D (a mapping table, manually or otherwise curated) are documented as the correct long-term shape but were not built — no current feature requires it (Phase 11/12 already correctly deferred every feature that would need it), and no safe way to populate it exists today (no reliable secondary key at scale, no committed manual-curation process, and the root cause — unenforced free-text data entry — remains unaddressed). **Zero code was written for Track A.** No customer record was read differently, merged, or modified as a result of this track.

## Track B — Business Rules Audit: documented, not implemented

Re-verified all 6 specifically-named business-rule areas (sales targets, collection targets, minimum stock levels, reorder quantity, lost-customer definition, customer risk score) plus 5 more carried over from Phase 11 (significant-change thresholds, sales-opportunity definition, repeat/new-customer definitions, department comparability, per-item recommendation confidence) against current source — confirmed none have been resolved by any code, including Phase 12's own disclosed engineering constants (`DISPATCH_TREND_CHANGE_PERCENT`, `PRODUCT_TREND_MIN_YEAR_COMPLETENESS_RATIO`, and the pre-existing `REVENUE_DROP_PERCENT`), which are explicitly not MD-approved rules. Produced `PHASE13_BUSINESS_RULES_AUDIT.md` (full technical detail) and `PHASE13_MD_DECISION_QUESTIONS.md` (a plain-language, 10-question version for the MD, each with why-it-matters, example options, and a recommended default only where one is already supported by existing practice — never presented as a system-preferred answer otherwise). **Zero code was written for Track B.**

## Track C — Express Server Test Infrastructure: audited, then implemented

Audit (`PHASE13_EXPRESS_TEST_AUDIT.md`) reconfirmed `server/` had zero test framework and zero test files, found the critical structural constraint that `src/index.ts` starts real cron schedulers and binds a real port as a side effect of import (so it must never be imported by a test), and identified exactly which routes/middleware are security-critical vs. thin proxies. Recommended Vitest + Supertest (matching the tooling already used in `next-app/`, minimal new dependencies, no transform-config overhead against the project's plain `tsc` setup) and a bounded Priority A test slice of 8 items.

**Implemented**: added `vitest`, `supertest`, `@types/supertest` as devDependencies; added a `test` script (`vitest run`) to `server/package.json`; wrote 7 new test files under `server/tests/` covering all 8 Priority A candidates (34 tests total):

1. `middleware.auth.test.ts` — `requireAuth`/`requireRole`, using a real signed JWT (real `JWT_SECRET`), not a mock of the auth boundary itself.
2. `middleware.validate.test.ts` — Zod-backed request validation.
3. `config.env.test.ts` — all 4 branches of the Phase 10.1 `resolveCorsOrigins()` CORS fix, previously only manually spot-checked.
4. `routes.stock-dispatch-log.test.ts` — the real `stock.routes.ts` router mounted in a throwaway Express app (never `index.ts`), `pyClient` mocked, asserting the Phase 10.1 `/dispatch-log` fix (401/403/200) plus confirming `/summary` remains open.
5. `routes.alerts-cache-scoping.test.ts` — uses the REAL `services/cache.ts` (not mocked) to prove role-scoped caching actually works, not just that the code looks right — the exact bug class the route's own comment warns against.
6. `services.scheduler.test.ts` — the Phase 10.1 Kill-Switch gate via `runJobNow()` (never `startScheduler()`, which would register real cron timers): active → skip with zero send; inactive → runs; zero alerts → no send even when active check passes; kill-switch check itself erroring → fails open (job still runs, matching the documented design).
7. `routes.notifications-send-daily-briefing.test.ts` — the Phase 12 `/send-daily-briefing` route: 401/403/400×2/200, confirming the recipient list sent to FastAPI is always exactly what was provided, never a default.

**No production file under `server/src/` was modified.** Only `server/package.json` (added devDependencies + one script) and the new `server/tests/` directory changed. `npx tsc -p .` (the real production build command) still compiles cleanly, and confirmed the `tests/` directory is excluded from the build output (`tsconfig.json`'s `include` is scoped to `src/**/*` and `scripts/**/*` — untouched).

**Live verification confirmed zero behavior change**: a fresh Express server (with the new devDependencies installed) produced byte-identical 401/403/200 results to Phase 12's own live verification for `/dispatch-log` and `/alerts`.

## Role security verification

Every existing role gate was re-confirmed unchanged by reading current source (no Track A or Track B code exists to gate, since neither wrote any code; Track C's new tests exercise, but do not modify, existing gates). No new role constant was created anywhere this phase.

## Data authority verification

- Outstanding: no Track A/B/C code reads or touches any outstanding figure; Track C's scheduler test mocks `pyClient` entirely, never touching real data.
- Stock: same — no real stock data is read by any new test; all `pyClient` calls are mocked.
- Customer identity: explicitly NOT treated as authoritative anywhere — Track A's entire conclusion is that no cross-source join should be built without a verified identity rule, and none was built.
- Business rules: every gap in `PHASE13_BUSINESS_RULES_AUDIT.md` remains explicitly labeled BUSINESS RULE REQUIRED / BUSINESS TARGET REQUIRED — none was silently converted into a default or heuristic.

## Automation safety

No code in any of the 3 tracks modifies a business record, merges a customer, deletes anything, creates a purchase, sends an order, or changes an invoice/balance/Tally entry. Track C's tests only ever call mocked `pyClient` functions — no test in this phase made a real network call to FastAPI, Gmail, WhatsApp, or Tally.

## Files created

```
Documentation:
  PHASE13_CUSTOMER_IDENTITY_AUDIT.md
  PHASE13_CUSTOMER_IDENTITY_ARCHITECTURE.md
  PHASE13_BUSINESS_RULES_AUDIT.md
  PHASE13_MD_DECISION_QUESTIONS.md
  PHASE13_EXPRESS_TEST_AUDIT.md
  PHASE13_IMPLEMENTATION_REPORT.md
  PHASE13_TEST_REPORT.md
  PHASE13_KNOWN_LIMITATIONS.md

Express tests:
  server/tests/middleware.auth.test.ts
  server/tests/middleware.validate.test.ts
  server/tests/config.env.test.ts
  server/tests/routes.stock-dispatch-log.test.ts
  server/tests/routes.alerts-cache-scoping.test.ts
  server/tests/services.scheduler.test.ts
  server/tests/routes.notifications-send-daily-briefing.test.ts
```

## Files modified

```
server/package.json   (+test script, +vitest/supertest/@types/supertest devDependencies)
```

No file under `server/src/`, `agent_core/`, `fastapi_service/`, `next-app/`, or `web/` was modified this phase.

## `web/` confirmation

```
$ git status --porcelain -- web
?? web/
```
Untracked directory only — unchanged, as in every prior phase.

## Git status (report only — no mutation)

No `git init`, `add`, `commit`, or history-modifying command was run this phase.

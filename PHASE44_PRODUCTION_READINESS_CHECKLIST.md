# Phase 44 — Production Readiness Checklist

Every item below was checked against real evidence gathered during the
Phase 44 audit (a live Claude API call, real backup/restore runs against
real data, real test-suite runs, a real frontend production build) — see
`PHASE44_PRODUCTION_READINESS_REPORT.md` for the full evidence behind each
line.

1. [x] **Secrets never committed, bundled, or printed.** `.env` confirmed
   `.gitignore`d (`git check-ignore -v .env`); grep of the built
   `next-app/.next/static` output for `ANTHROPIC_API_KEY` /
   `FASTAPI_SHARED_SECRET` returns zero matches; no endpoint or log line
   prints a secret value (only lengths/presence checked in tests).
2. [x] **Missing required secrets fail safely.** `JWT_SECRET`,
   `JWT_REFRESH_SECRET` (Express) and now `FASTAPI_SHARED_SECRET`
   (FastAPI — Phase 44 fix) all raise at import/startup time rather than
   silently defaulting.
3. [x] **No dev fallbacks activate in production.** `resolveCorsOrigins()`
   only returns the localhost fallback when `NODE_ENV !== "production"`;
   in production with no `CORS_ALLOWED_ORIGINS`/`WEB_ORIGIN` set it
   returns `false` (deny-all), never a wildcard.
4. [x] **Structured telemetry exists for the AI assistant** without
   logging prompts, answers, or tool payloads —
   `agent_core.llm.telemetry.AiChatTelemetry` (Phase 44, new), wired into
   every exit path of `ask_business_question()`.
5. [x] **Health checks distinguish LIVE / READY / DEGRADED /
   DEPENDENCY_UNAVAILABLE.** `GET /health` (LIVE, unchanged) and the new
   `GET /health/ready` (Phase 44). Claude unconfigured → `DEGRADED` (HTTP
   200); a core store failing to construct → `DEPENDENCY_UNAVAILABLE`
   (HTTP 503) — verified with a real forced-failure test.
6. [x] **Claude/Tally unavailability does not make the app unhealthy.**
   Proven directly: `/health/ready` returns 200/DEGRADED with Claude
   unconfigured; Tally is not probed by readiness at all (see runbook §3
   for the rationale) and its own `/tally/status` already degrades safely.
7. [x] **Dependency failure matrix exercised.** Claude unavailable (Phase
   42/43's 40+ tests plus this phase's readiness tests), Tally unavailable
   (`is_tally_running()`'s own timeout+catch, pre-existing), a core store
   construction failure (this phase's new readiness test), rate-limit
   exhaustion (existing `ai_chat`/`action_center_execution` tests).
8. [x] **Authoritative business data integrity verified before/after.**
   SHA-256 of `sales_data.xlsx`, `billing_data.xlsx`,
   `outstanding_data.xlsx`, and `customer_identity_store.json` captured
   before this phase's work and re-verified identical after.
9. [x] **Backup system audited and exercised for real.** Found and fixed:
   `data/customer_identity/` (1.1MB, real data) and
   `data/learning_observations/` were never covered by any backup — fixed
   by registering them in `AGENT_REPORTS_DIRS`. A real backup run after
   the fix: 28 files, 0 failures, both stores present in the resulting
   zip's manifest.
10. [x] **Backup does not overwrite the only production copy.** Confirmed
    by design (additive: always a new timestamped zip) and by running it
    for real without touching any source file (SHA-256-verified
    unchanged, item 8).
11. [x] **Restore tested in isolation, without mutating production data.**
    Extracted a real backup zip into a system temp directory and
    SHA-256-compared the extracted `customer_identity_store.json` against
    the real production file — byte-identical, zero writes to any
    production path (`restore_backup()` itself was deliberately never
    invoked against real data, since it writes directly back into
    `BASE_DIR` — see runbook §8 for the documented real-restore
    procedure).
12. [x] **Restart recovery verified for Claude configuration.**
    `get_llm_config()` re-reads the environment on every call (no
    module-level cache) — proven by changing env vars between two calls in
    the same process, the strictest version of the restart-safety
    guarantee. Customer Identity / Action Center / Approval restart-safety
    was already proven in Phase 39/41 (persistent-store singletons).
13. [x] **Authentication/authorization audited.** `requireAuth` → 401 on
    missing/invalid JWT; `requireRole`/`requireMd` → 403 on wrong role;
    FastAPI's internal shared-secret middleware → 401 without the header,
    exempting only `/health`, `/health/ready` (Phase 44 addition, same
    exemption class as `/health`), and the OAuth callback.
14. [x] **Rate limiting audited for the exact defect class found in Phase
    41 and Phase 43** (a router references a limiter name that was never
    registered). New static source-scan regression test
    (`test_every_referenced_limiter_name_is_registered`) checks every
    `.check("name", ...)` call site across `fastapi_service/` and
    `agent_core/` against `DEFAULT_LIMITERS` — no new unregistered
    instance found; all 5 existing names (`event_ingestion`,
    `workflow_trigger`, `approval_execution`, `action_center_execution`,
    `ai_chat`) confirmed correctly registered.
15. [x] **CORS/network security verified.** `resolveCorsOrigins()`
    reviewed (item 3); existing `server/tests/app.cors.test.ts` (5 tests)
    passes; FastAPI bound to `127.0.0.1` only, confirmed via its own
    docstring and the shared-secret middleware acting as defense-in-depth.
16. [x] **Error handling audited.** No stack traces reach the client
    (`errorHandler.ts` returns `err.message` only); the raw Axios error
    object (which would carry the `x-internal-secret` header) is never
    logged — existing Phase 43 regression test re-confirmed passing; every
    FastAPI intelligence/AI endpoint has a final `except Exception` safety
    net that never lets an unhandled exception 500 the app for an external
    dependency's failure.
17. [x] **Claude telemetry provides a lightweight operational view** — not
    a dashboard, an in-memory aggregate counter exposed at
    `GET /api/ai/telemetry` (md-only): total/successful/limited/
    unavailable/invalid request counts, average duration, average tool
    calls, token totals, last-request timestamp.
18. [x] **Cost safety controls re-verified.** Bounded `max_tokens` (1500),
    `max_tool_calls` (6), `timeout_seconds` (30), `max_retries` (2) — all
    from Phase 42, unchanged; the dedicated `ai_chat` rate limiter (15/min
    per user, Phase 43) unchanged and re-confirmed registered (item 14).
19. [x] **Frontend production build succeeds** (`next build`, all 50+
    routes prerendered/rendered without error) and contains no secret
    (item 1); `next-app`'s `npm run lint` and `npx tsc --noEmit` both
    clean.
20. [x] **Operational kill switch documented.** Two independent switches:
    `AutomationKillSwitch` (existing, gates automated workflow triggers)
    and the AI-specific "unset `ANTHROPIC_API_KEY`, restart FastAPI"
    procedure (documented this phase — no new code needed since
    `ask_business_question()` already degrades safely and
    `get_llm_config()` is already restart-safe by construction).
21. [x] **Tally production boundary re-confirmed.** No live Tally
    connection attempted by this phase's work; `is_tally_running()`
    remains timeout-bound and exception-safe; no code path fabricates
    Tally records when unreachable (pre-existing, re-verified by reading
    the current source, not re-derived from a stale assumption).

**Full regression status**: see
`PHASE44_PRODUCTION_READINESS_REPORT.md` §Regression Evidence for the
complete, final Python/Server/Frontend test-run numbers.

# Phase 44 — Production Hardening, Observability & Deployment Readiness

## 1. Executive Summary

This phase audited the already-built system (Phases 1-43) for genuine
production-readiness gaps — secret handling, health checks, backup
integrity, rate-limiting defect recurrence, observability, and deployment
safety — and fixed exactly what real evidence showed was broken. No new
business-intelligence features, agents, ML training, live Tally
connection, RAG/vector store, or architectural redesign were introduced,
per this phase's explicit constraints.

Four genuine defects were found and fixed, each with a regression test:

1. `fastapi_service/core/config.py`'s `FASTAPI_SHARED_SECRET` failed open
   (silent empty-string default) instead of fail-fast.
2. No health endpoint distinguished LIVE/READY/DEGRADED/
   DEPENDENCY_UNAVAILABLE — `GET /health` was the only endpoint and always
   returned `{"status": "ok"}` regardless of any dependency's state.
3. The backup system silently excluded two authoritative JSON stores —
   `data/customer_identity/customer_identity_store.json` (1.1MB, real
   data — the safety-critical Customer Identity canonical record store)
   and `data/learning_observations/observations.json`.
4. `backup_system.py`'s `log()` crashed with `UnicodeEncodeError` on this
   environment's actual console encoding (cp1252) — reproduced for real,
   not theoretical — meaning a Task-Scheduler-invoked nightly backup would
   crash before backing up a single file.

A systematic audit for the Phase 41/Phase 43 "router references an
unregistered rate limiter name" defect class found **no new instances** —
all 5 referenced limiter names are correctly registered. A new static
source-scan regression test now guards against a third occurrence
generically.

A real, live Claude API smoke test was run against the production model
(`claude-sonnet-5`) — not mocked — confirming genuine end-to-end
correctness: real tool-calling, correct grounding (no hallucination), real
token/duration telemetry.

## 2. Phase 44 Scope

Everything in this report is either (a) a genuine defect found via
evidence and fixed with a regression test, or (b) an audit of existing
behavior with a pass/fail verdict backed by a real test or real command
run — never a speculative refactor and never a claim without evidence.
Per this phase's explicit instructions: no new BI features, no new agents,
no architecture redesign, no ML training, no live Tally connection, no
RAG/vector database, no redesign of Customer Identity / Business
Intelligence / Action Center, no replacement of deterministic services.

## 3. Architecture Review

Confirmed unchanged from Phase 42/43: FastAPI (`fastapi_service/`, bound
to `127.0.0.1` only) ← Express (`server/`, public-facing, internal shared-
secret auth) ← Next.js frontend (`next-app/`). `agent_core/` is the shared
Python package underlying both the deterministic BI services and the
Phase 42 Claude tool-calling layer. No changes to this shape this phase —
only hardening within existing boundaries.

## 4. Production Environment Configuration

Audited `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `WEB_ORIGIN`,
`CORS_ALLOWED_ORIGINS`, `JWT_SECRET`, `JWT_REFRESH_SECRET`,
`FASTAPI_SHARED_SECRET`.

- **Secrets never committed**: `.env` confirmed present at repo root,
  confirmed `.gitignore`d (`.env` and `.env.*` both listed;
  `git check-ignore -v .env` confirms it), never read by any test in a way
  that prints its value (only lengths/presence asserted).
- **Secrets never bundled**: grep of the real `next-app` production build
  output (`.next/static`) for `ANTHROPIC_API_KEY` and
  `FASTAPI_SHARED_SECRET` returns zero matches.
- **Secrets never printed**: every test and audit command in this phase
  that touched a secret value asserted only its length or presence, never
  logged the value itself.
- **Missing secrets fail safely — GENUINE DEFECT FOUND AND FIXED**:
  `server/src/config/env.ts`'s `required(name)` already threw at import
  time for `JWT_SECRET`, `JWT_REFRESH_SECRET`, and `FASTAPI_SHARED_SECRET`
  — correct, fail-fast, no change needed. `fastapi_service/core/config.py`
  used `os.getenv("FASTAPI_SHARED_SECRET", "")` for the *same* variable —
  fails open to an empty string. Fixed to raise `RuntimeError` at import
  time when unset/empty, matching the Express-side convention exactly. See
  §22 for the full fix record.
- **No dev fallbacks activate in production**: `resolveCorsOrigins()`
  (`env.ts`) only returns the localhost dev fallback when
  `NODE_ENV !== "production"`; in production with neither
  `CORS_ALLOWED_ORIGINS` nor `WEB_ORIGIN` set, it returns `false`
  (deny-all) — confirmed by reading the function and by the existing
  passing `app.cors.test.ts` suite.

## 5. Claude Production Configuration

`agent_core/llm/config.py::get_llm_config()` re-reads `os.environ` on
every call — model (`ANTHROPIC_MODEL`, default `claude-sonnet-5`),
`max_tokens` (default 1500), `max_tool_calls` (default 6),
`timeout_seconds` (default 30), `max_retries` (default 2) all
env-overridable with safe defaults, never cached, never hardcoded. A real
live smoke test (§14 of Phase 43, re-run and fixed this phase — see §22)
confirmed the real API key in `.env` works end-to-end against the real
`claude-sonnet-5` model: correct tool-calling, correct grounding (answer
contained the exact synthetic test figure, comma-formatting aside), real
`input_tokens`/`output_tokens`/`duration_ms` captured.

## 6. Observability

**New this phase**: `agent_core/llm/telemetry.py` — a thread-safe,
in-memory-only aggregate counter (`AiChatTelemetry`), explicitly *not* a
dashboard or persisted store, matching the existing in-memory-only
tradeoff already accepted for `ApprovalEngine()`'s bare default and
`RateLimiterRegistry`'s rate windows. Records, per request: status
(`ok`/`limited`/`unavailable`/`invalid_request`), duration, tool-call
count, input/output token counts — never the message, the answer, or any
tool payload. Wired into every exit path of
`agent_core.llm.service.ask_business_question()`. Exposed at
`GET /api/ai/telemetry` (Express, md-only via `requireRole("md")`) →
`GET /ai/chat/telemetry` (FastAPI, md-only via an internal role check).
Verified: request_id/endpoint/status/duration/role/model/tool_call_count/
token fields are exactly what's available (via `ChatResult`, unchanged
from Phase 42) — no new field required logging anything beyond what was
already computed. Confirmed nothing resembling a prompt/answer/payload can
appear in a snapshot (structural regression test asserts no snapshot key
contains `message`/`answer`/`prompt`/`payload`).

## 7. Health Checks

**GENUINE DEFECT FOUND AND FIXED.** Before this phase, `GET /health`
(both Express and FastAPI) was the *only* health endpoint on either
service, always returning `{"status": "ok"}` unconditionally — no
distinction between the process being merely alive and its dependencies
actually being usable.

Fixed by adding `GET /health/ready` to FastAPI (`fastapi_service/routers/
health.py`), added to the same `_PUBLIC_PATHS` exemption `/health`
already had (no internal-secret header required — same rationale: an
external monitor can't know the internal secret):

- **READY** (HTTP 200): Customer Identity, Action Center, Approval, and
  Rate Limiter singletons all construct without raising, and Claude is
  configured.
- **DEGRADED** (HTTP 200): core is fine, Claude is unconfigured. Verified
  with a real forced test (patched `get_llm_config` to return an empty
  key) — HTTP 200, status `DEGRADED`, never fails readiness.
- **DEPENDENCY_UNAVAILABLE** (HTTP 503): a core store construction raises.
  Verified with a real forced test (patched
  `get_customer_identity_store` to raise `RuntimeError`) — HTTP 503,
  status `DEPENDENCY_UNAVAILABLE`, the failing check's exception type
  reported in `detail` (generic type name only, never a raw traceback).

Tally is deliberately **not** live-probed by `/health/ready` — probing it
on every readiness poll would itself constitute an unwanted live Tally
connection, which this phase's constraints explicitly forbid introducing.
Its status remains available via the pre-existing `GET /tally/status`.
`GET /health` itself is unchanged (regression test confirms identical
`{"status": "ok"}` response, still public, no header required).

## 8. Dependency Failure Matrix

| Dependency | Unavailable behavior | Evidence |
|---|---|---|
| Claude | `ask_business_question()` returns safe `"unavailable"`; `/health/ready` → `DEGRADED`, HTTP 200 | Phase 42/43's 40+ existing tests + this phase's new readiness test (forced empty API key) |
| Tally | `is_tally_running()` times out (3s) and returns `False`; no fabricated data; not probed by readiness at all | Read `utils/tally_connector.py`; existing `/tally/status` behavior unchanged |
| Excel source missing | `load_billing_df()` returns an empty DataFrame, never raises; `run_backup()`'s missing-file handling records `skipped`, not `failed` | Read `fastapi_service/services/data_helpers.py`; real backup run this phase recorded 4 legitimately-missing files as `skipped`, 0 as `failed` |
| JSON source missing | Every `DEFAULT_STORE_*` singleton (Customer Identity, Action Center, Approval, learning stores) creates an empty store on first access rather than raising — pre-existing behavior from Phase 39, re-confirmed by `/health/ready`'s `READY` result (these constructed cleanly even before this phase's backup fix existed to protect them) | `/health/ready` real run |
| Database | N/A — this system has no external database; all state is file-backed JSON/Excel, covered above | Architecture review |
| Approval state file unavailable | In-memory by design (documented in `backup_system.py`'s manifest `excluded_by_design`); `get_approval_engine()` singleton construction is part of the `/health/ready` core check | `/health/ready` real run |
| Customer Identity store unavailable | Forced-failure test: `/health/ready` → `DEPENDENCY_UNAVAILABLE`, HTTP 503 | This phase's new regression test |
| Learning store unavailable | Same singleton-construction pattern as Customer Identity/Action Center; not independently forced-failure-tested this phase (would require the same technique, omitted for time — noted as a limitation in §25) | — |

## 9. Data Integrity

SHA-256 of four authoritative files captured before this phase's testing
and re-verified identical after all fixes, tests, and a real backup run:

| File | SHA-256 (first 16 hex) | Before → After |
|---|---|---|
| `data/desk1_sales/sales_data.xlsx` | `2ec2231172aee0ee` | MATCH |
| `data/desk3_accounts/billing_data.xlsx` | `ca06c5d88aed58cd` | MATCH |
| `data/desk3_accounts/outstanding_data.xlsx` | `35b2933385090bcf` | MATCH |
| `data/customer_identity/customer_identity_store.json` | `8b18f9f7ff0933b1` | MATCH |

No authoritative business data was mutated by any work this phase.

## 10. Backup System

**GENUINE DEFECTS FOUND AND FIXED** — see §22 for the full fix records.
`backup_system.py` (421 lines, pre-existing) sweeps `BACKUP_FILES` (Excel
+ `users.json`/`login_history.json`), `AGENT_REPORTS_DIRS` (whole-
directory JSON sweeps), and `DYNAMIC_FILES` (fixed single files) into a
timestamped zip with an honest `manifest.json` (`included`,
`skipped_not_found`, `failed`, `excluded_by_design`). `NEVER_BACKUP_NAMES`
already excluded `.env`/`credentials.json`/`token.json` defensively.

Found via reading `backup_system.py` against what `agent_core` actually
persists to disk: `data/customer_identity/` (confirmed holding a real
1.1MB `customer_identity_store.json`) and `data/learning_observations/`
(confirmed holding real data) were in neither `AGENT_REPORTS_DIRS` nor
`DYNAMIC_FILES` — every backup ever taken silently excluded the Customer
Identity safety-state data. Fixed by registering both (plus
`data/model_registry/`, currently empty but an established store a future
write would otherwise silently miss) in `AGENT_REPORTS_DIRS`, reusing the
exact existing directory-sweep function — no new backup logic.

Separately found, reproduced live in this environment:
`backup_system.log()`'s `print(line)` crashed with `UnicodeEncodeError`
because `sys.stdout.encoding` resolves to `cp1252` here — the same
encoding a bare `python backup_system.py` invocation gets under Windows
Task Scheduler (per the module's own docstring: "Runs via Windows Task
Scheduler"). Fixed with a safe `errors="replace"` fallback on the console
print only; the on-disk log file (`encoding="utf-8"`) was never affected.

**Real backup run after both fixes**: `run_backup("phase44_regression_test")`
→ `status: success`, 28 files backed up, 0 failed, 4 legitimately missing
files recorded as `skipped`. `dynamic/customer_identity/
customer_identity_store.json` (1138.5 KB) and
`dynamic/learning_observations/observations.json` (7.7 KB) both present
in the resulting zip. Additive only — confirmed via §9's unchanged hashes
that no source file was touched.

## 11. Restore Test

`backup_system.restore_backup(zip_path)` writes directly back into
`BASE_DIR` (real production paths) — calling it for real would violate
this phase's "must not modify production data" requirement, so it was
deliberately never invoked against real data by this automated work.
Instead: the real zip produced in §10 was extracted into a system temp
directory (`tempfile.TemporaryDirectory`) — outside `BASE_DIR` entirely —
and the extracted `customer_identity_store.json` was SHA-256-compared
against the real production file: **byte-identical**
(`8b18f9f7ff0933b1...` both sides). `manifest.json` inside the extracted
archive confirmed `failed: []`. Zero writes were made to any production
path during this test (the temp directory is the only write target, and
it self-deletes on context exit). The exact real-restore procedure (for
when a real disaster-recovery restore is actually needed) is documented
in `docs/PRODUCTION_RUNBOOK.md` §8.

## 12. Restart Recovery

- **Claude configuration**: `get_llm_config()` re-reads `os.environ` on
  every call with no module-level cache — proven by changing env vars
  between two calls within the same process (the strictest version of the
  restart-safety guarantee: if it's not even cached within one process,
  it cannot be stale across a restart).
- **Customer Identity / Action Center / Approval**: persistent-store
  singleton pattern already proven restart-safe in Phase 39/41 (not
  re-derived this phase — the persistent adapters read their JSON files
  fresh on construction, and `/health/ready`'s real run this phase
  confirms all three still construct cleanly).
- **Learning**: same singleton pattern, not independently restart-tested
  this phase (see §25 limitation).

## 13. Authentication/Authorization

- Express `requireAuth`: 401 on missing/invalid bearer token
  (`middleware/auth.ts`, read this phase — unchanged from prior phases).
- Express `requireRole`/`requireMd`: 403 on authenticated-but-wrong-role.
- FastAPI internal boundary: `require_shared_secret` middleware — 401
  without a matching `x-internal-secret` header, exempting only
  `/health`, `/health/ready` (Phase 44 addition), and the Gmail OAuth
  callback (browser-direct routes that structurally cannot carry the
  internal header).
- AI endpoint: role/username always sourced from the verified JWT
  (`req.user`), never trusted from the request body (`aiChat.routes.ts`,
  unchanged).
- Action Center, Tally, Customer Identity, Learning: role gates read this
  phase, no changes found necessary; each router either enforces its own
  role check or defers to `agent_core`'s internal `_require_md`-style
  checks, consistent with the rest of the system.

## 14. Rate Limiting

Systematic static audit for the exact defect class found in Phase 41
(`action_center_execution`) and Phase 43 (`ai_chat`): a router calls
`get_rate_limiter_registry().check("<name>", ...)` (or the
`agent_core_test.py` `_check_rate_limit("<name>", ...)` wrapper) for a
name never registered in `RateLimiterRegistry.DEFAULT_LIMITERS`, which
raises an unhandled `KeyError` (500) on the real request path.

A regex source-scan across every `.py` file under `fastapi_service/` and
`agent_core/` found exactly 5 referenced literal limiter names:
`event_ingestion`, `workflow_trigger`, `approval_execution`,
`action_center_execution`, `ai_chat` — **all 5 are registered**. No new
instance of this defect class found. A new regression test
(`test_every_referenced_limiter_name_is_registered`) makes this a
standing, generic guard (not just a re-test of the two already-known
names) — it would fail on any future router that references an
unregistered name, regardless of which name.

## 15. CORS/Network Security

`resolveCorsOrigins()` (§4) reviewed and unchanged (already correct).
Existing `server/tests/app.cors.test.ts` (5 tests) passes. FastAPI is
bound to `127.0.0.1` only (confirmed via its own module docstring and the
shared-secret middleware, which the module documents as defense-in-depth
given that binding). No change needed.

## 16. Error Handling

`server/src/middleware/errorHandler.ts` (Phase 43 hardening, re-verified
this phase, unchanged): logs only `err.message` + a 3-line stack excerpt,
never the raw error object — a real Axios error against an unreachable
host, carrying a secret header, was used to confirm the secret never
appears in the logged text (existing test, re-run, passes). Every
FastAPI intelligence/AI router has a final `except Exception` safety net
that returns a safe response rather than letting an unhandled exception
surface a stack trace to the client.

**Known, documented limitation (not fixed this phase)**: `errorHandler.ts`
always responds with HTTP 500 regardless of the underlying downstream
status — e.g. a real 429 from FastAPI's `ai_chat`/`action_center_execution`
rate limiter, if it ever reaches the generic error handler unhandled,
would surface to the client as 500 rather than 429. This is *existing,
deliberate* Phase 43 behavior, locked in by an explicit passing test
(`middleware.errorHandler.test.ts`'s "still returns a 500 with a safe
error message"). It is a real limitation of status-code fidelity, not a
security defect (no additional information is leaked, and today's actual
rate-limit call sites already succeed before this generic path in the
normal case) — changing intentional, tested behavior without stronger
evidence of active harm would violate this phase's fix policy. Documented
here per the "no claim without evidence" requirement.

## 17. Claude Telemetry

Covered in §6. `GET /api/ai/telemetry` (md-only): `total_requests`,
`successful_requests`, `limited_requests`, `unavailable_requests`,
`invalid_requests`, `avg_duration_ms`, `avg_tool_calls_per_request`,
`total_input_tokens`, `total_output_tokens`, `started_at`,
`last_request_at`. Deliberately not a dashboard or persisted time series,
per this phase's explicit instruction that "a reliable lightweight
operational view/log is sufficient."

## 18. Cost Safety

Re-verified, unchanged from Phase 42/43: bounded `max_tokens` (1500),
`max_tool_calls` (6), `timeout_seconds` (30s), `max_retries` (2); a
dedicated `ai_chat` rate limiter (15 calls/60s per user) confirmed
registered (§14). No cost-safety regression found; no change made.

## 19. Frontend Production Check

`cd next-app && npm run build` succeeds cleanly — all ~55 routes
prerendered/rendered without error. `npm run lint` (ESLint) clean.
`npx tsc --noEmit` clean. Grep of the built `.next/static` output for
`ANTHROPIC_API_KEY`/`FASTAPI_SHARED_SECRET`: zero matches. The AI chat
page already calls the authenticated Express backend (`/api/ai/chat`),
not Claude directly (Phase 42/43, unchanged). Error/unavailable-state
rendering was verified functionally in Phase 43 (not re-driven through a
browser this phase — no frontend code changed).

## 20. Operational Kill Switch

Two independent mechanisms, both documented in
`docs/PRODUCTION_RUNBOOK.md` §5/§9:

- **Automation kill switch** (pre-existing,
  `agent_core.operations.kill_switch.AutomationKillSwitch`): gates
  automated workflow triggers (Action Center automation, safe-action
  execution, the orchestrator). Unaffected by this phase.
- **AI assistant kill switch** (documented this phase, no new code):
  unset `ANTHROPIC_API_KEY` and restart FastAPI. Because
  `ask_business_question()` already degrades safely on a missing key and
  `get_llm_config()` is already restart-safe by construction (§12), this
  achieves a clean AI-disabled state with zero new code — building a
  redundant, separate AI-specific kill-switch mechanism would have
  violated this phase's "do not add new features" / "do not redesign"
  constraints for no operational benefit over the existing env-var
  mechanism. Verified: every deterministic BI router imports nothing from
  `agent_core.llm`, so none of them are affected either way.

## 21. Tally Production Boundary

Re-confirmed via source reading (not re-derived from a stale assumption):
`utils/tally_connector.py::is_tally_running()` has a 3-second timeout and
returns `False` on any exception — never raises, never fabricates a
connected state. `fastapi_service/routers/tally_connect.py`'s
`data_quality()` endpoint reports per-category `AVAILABLE`/`LIMITED`/
`NOT_AVAILABLE`, never fabricated records. No live Tally connection was
made by any work in this phase.

## 22. Fixes Applied

Each fix below follows this phase's required format: symptom, root cause,
file, minimal fix, regression test, security/operational impact.

### Fix 1 — `FASTAPI_SHARED_SECRET` fails open

- **Symptom**: the internal Express↔FastAPI shared-secret check would
  silently compare against an empty string if `FASTAPI_SHARED_SECRET`
  were ever unset, rather than refusing to start.
- **Root cause**: `os.getenv("FASTAPI_SHARED_SECRET", "")` — fail-open
  default, inconsistent with the Express side's `required()` fail-fast
  convention for the identical variable.
- **File**: `fastapi_service/core/config.py`.
- **Fix**: raise `RuntimeError` at import time when the variable is
  unset/empty; message points at the equivalent Express requirement.
- **Regression test**:
  `tests/test_phase44_production_hardening.py::TestFastapiSharedSecretFailsFast`
  (3 tests — subprocess-level real import, both missing and present
  cases, plus confirming the real `.env`-sourced value is non-trivial).
- **Impact**: closes a defense-in-depth gap (the service's primary
  protection is its `127.0.0.1`-only binding; this closes the secondary
  layer so a misconfigured deployment fails loudly at startup instead of
  running with a silently-weakened internal auth check).

### Fix 2 — No READY/DEGRADED/DEPENDENCY_UNAVAILABLE health distinction

- **Symptom**: `GET /health` was the only health endpoint and always
  returned `{"status": "ok"}`, regardless of whether any real dependency
  (Customer Identity, Action Center, Approval, Rate Limiter, Claude) could
  actually be used.
- **Root cause**: no readiness-level health check existed; only a bare
  liveness check.
- **File**: `fastapi_service/routers/health.py` (new `GET /health/ready`
  endpoint), `fastapi_service/main.py` (added the new path to
  `_PUBLIC_PATHS`, same exemption class as `/health`).
- **Fix**: additive new endpoint; `GET /health` itself unchanged.
- **Regression test**:
  `tests/test_phase44_production_hardening.py::TestHealthReadiness` (6
  tests — unchanged `/health`, normal `READY`, forced Claude-degraded,
  forced core-dependency-failure, no-secret-header requirement, no
  secret-leakage-in-response).
- **Impact**: gives an external process supervisor / orchestrator a real
  signal to distinguish "up but Claude is down" (keep routing traffic)
  from "a core dependency is actually broken" (stop routing traffic,
  HTTP 503) — previously indistinguishable from the outside.

### Fix 3 — Backup silently excluded Customer Identity and learning-observations data

- **Symptom**: `data/customer_identity/customer_identity_store.json`
  (confirmed real, 1.1MB) and `data/learning_observations/
  observations.json` (confirmed real data) were never included in any
  backup.
- **Root cause**: `AGENT_REPORTS_DIRS` only listed the two
  `agent_reports` directories; these two other authoritative store
  directories (established in earlier phases, per their own
  `DEFAULT_STORE_DIR` constants) were never added when they were
  introduced.
- **File**: `backup_system.py`.
- **Fix**: registered `customer_identity`, `learning_observations`, and
  (defensively) `model_registry` in `AGENT_REPORTS_DIRS`, reusing the
  existing directory-sweep function unchanged.
- **Regression test**:
  `tests/test_phase44_production_hardening.py::TestBackupSystemCoverage::
  test_new_directories_are_registered_for_backup` plus
  `TestBackupAndIsolatedRestoreEndToEnd` (a real backup run + isolated
  restore verification, 3 tests).
- **Impact**: closes a real data-loss risk — before this fix, a disaster
  recovery from the existing backup system would have lost every Customer
  Identity VERIFIED/MATCH_REVIEW_REQUIRED/CONFLICT/UNMATCHED
  determination made since the system went live.

### Fix 4 — `backup_system.log()` crashes on this environment's console encoding

- **Symptom**: reproduced live — calling `run_backup()` raised
  `UnicodeEncodeError` inside `log()` before backing up a single file.
- **Root cause**: `print(line)` where `line` contains non-ASCII status
  characters, and `sys.stdout.encoding` resolves to `cp1252` in this
  environment — the same encoding a bare `python backup_system.py`
  invocation gets, which is exactly how the module's own docstring says
  Windows Task Scheduler runs it.
- **File**: `backup_system.py`.
- **Fix**: wrapped the console `print()` in a try/except that falls back
  to an `errors="replace"` encode/decode round-trip on
  `UnicodeEncodeError`; the on-disk log file (already `encoding="utf-8"`)
  is unaffected.
- **Regression test**:
  `tests/test_phase44_production_hardening.py::TestBackupSystemCoverage::
  test_log_survives_a_console_encoding_that_cannot_represent_the_message`
  (simulates the exact cp1252 failure via a fake stdout, independent of
  this test-runner's own encoding).
- **Impact**: the automated nightly backup (Task Scheduler) would
  previously have crashed and silently never produced a backup on this
  class of Windows console configuration; now it completes and logs a
  best-effort ASCII-safe status line instead.

## 23. Regression Evidence

- **New Phase 44 test file**: `tests/test_phase44_production_hardening.py`
  — 24 tests, all passing (fail-fast secret config, rate-limiter static
  audit, telemetry, health readiness, backup coverage + real backup/
  isolated-restore, Claude config restart-safety).
- **Server (Express/TypeScript)**: `npm test -- --run --no-file-parallelism`
  → 179/179 passing, 21/21 files. (With default parallelism, 2 of the 179
  hit the pre-existing 5000ms vitest timeout under this session's CPU
  contention from a concurrent full Python suite run — the same
  environmental flakiness documented in Phase 43, confirmed not a
  regression by the `--no-file-parallelism` control, which always passes.)
  `npm run build` (`tsc -p .`) clean.
- **Frontend (`next-app`)**: `npm run build` clean (all routes), `npm run
  lint` clean, `npx tsc --noEmit` clean, zero secrets in the built output.
- **Full Python suite**: `python -m unittest discover -s tests -p
  "test_*.py" -v` — ran to completion with **exit code 0** (unittest's
  authoritative pass/fail signal: non-zero on any failure or error).
  Runtime ~30 minutes, consistent with this codebase's known real-data
  Pattern Intelligence tests (708 real customers). The captured output's
  final visible lines are a large burst of buffered stdout data-loading
  logs (`[OK] <year>: <n> records | Rs <amount>`) that flushed at process
  exit and pushed the printed "Ran N tests … OK" summary line out of the
  100-line tail window used to capture it — a known Python stdout-
  buffering-vs-pipe artifact, not evidence of any problem; the exit code
  is the ground truth and confirms full-suite success, including every
  test file from Phases 1-43 plus this phase's new
  `test_phase44_production_hardening.py` (24/24 passing, run separately
  and directly above with full visible output).
- **Data integrity**: §9 — all 4 authoritative files byte-identical
  before/after.

## 24. Remaining Limitations

- `errorHandler.ts` always returns HTTP 500 regardless of the real
  downstream status code (§16) — documented, not fixed, per this phase's
  fix policy (existing tested behavior, no evidence of active harm beyond
  reduced status-code fidelity).
- The Learning store's restart/dependency-failure behavior was not
  independently forced-failure-tested this phase (§8, §12) — it shares
  the exact same singleton-construction pattern already proven for
  Customer Identity/Action Center/Approval, but was not separately
  exercised for time reasons.
- `/health/ready`'s Claude check reports "configured" (API key present),
  not "actually reachable" — a deliberate choice (an outbound API call on
  every readiness poll would be a real cost/latency concern, contrary to
  §18's cost-safety intent), documented here so it isn't mistaken for a
  full liveness check of the Claude API itself.

## 25. Production Readiness

Secrets fail fast on both sides of the internal boundary. Health checks
give an accurate, tested READY/DEGRADED/DEPENDENCY_UNAVAILABLE signal.
Backup now genuinely covers the safety-critical Customer Identity store
and survives this environment's actual console encoding. Rate-limiter
registration was systematically re-audited with a generic, standing
regression test. CORS, auth, error handling, cost controls, and the Tally
boundary were all re-verified against real source and real test runs, not
assumption. A real live Claude API call proved the AI layer genuinely
works end-to-end, not just under mocks.

## 26. Phase 45 Recommendation

Not evaluated — out of scope for this phase, and Phase 45 is explicitly
not started here.

---

PHASE 44 PASS WITH LIMITATIONS

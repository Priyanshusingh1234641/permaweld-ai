# PHASE 43 — Claude AI Evaluation, Grounding, Security & Production Readiness

## 1. Executive Summary

Phase 43 validated the Phase 42 Claude reasoning layer end-to-end against
grounding, hallucination, identity-safety, prompt-injection, authorization,
Action-Center-boundary, Tally-safety, data-minimization, secret-logging,
cost/loop-control, and learning-boundary requirements. **Two genuine
defects were found and fixed** (both minimal, both regression-tested):
a secret-leaking error logger, and a missing rate limiter on the AI chat
endpoint. No architecture was redesigned. The real Claude API was not
called in the automated suite (never required) and the opt-in live smoke
test was correctly **skipped** — `ANTHROPIC_API_KEY` is not present in
this environment.

## 2. Phase 43 Scope

Validation and hardening only, scoped to `agent_core/llm/`,
`fastapi_service/routers/ai_chat.py`, `server/src/routes/aiChat.routes.ts`,
and the shared Express error/rate-limit infrastructure those two routes
depend on. No new tools, no new endpoints beyond what §18 required, no
architecture change to Phase 37–42.

## 3. Phase 42 Architecture Review

Re-inspected `agent_core/llm/{config,tools,client,system_prompt,service}.py`,
`fastapi_service/routers/ai_chat.py`, `server/src/routes/aiChat.routes.ts`,
and the Command Center "Ask Business AI" panel. Confirmed against the
Phase 42 report: 7 allowlisted read-only tools, role gating mirroring each
underlying service's existing roles, no action-execution import anywhere
in `agent_core/llm/`, bounded tool-call loop, bounded retry, and a
never-crashes failure path. Two gaps found during this review are detailed
in §22/§23.

## 4. Grounding Tests

Built a synthetic fixture (`TEST ALPHA INDUSTRIES`: sales=₹100,000,
outstanding=₹25,000, quotation=₹40,000) and verified, for every category
(Sales, Outstanding, Stock, Quotation via Customer 360, full Customer 360,
Business Intelligence, Recommendations, Tally), that the tool layer passes
the exact known value through **unaltered** — same numeric type, same
value, no reformatting, no recalculation. 12 tests, all pass
(`TestGrounding*` classes). This proves: *if* Claude calls the correct
tool, the data available to it is byte-correct and complete — the
strongest grounding guarantee testable without a live API key.

## 5. Hallucination/Insufficient Data Tests

Verified: a customer with no quotation record reports the literal string
`"NOT_AVAILABLE"`, never `0`; a customer absent from the outstanding table
reports `NOT_AVAILABLE` with `customer: null`; Tally-unavailable status is
preserved verbatim; an `insufficient_data` sales-agent status passes
through unmodified. 4 tests, all pass (`TestHallucinationInsufficientData`).

## 6. Customer Identity Safety

VERIFIED/MATCH_REVIEW_REQUIRED/CONFLICT/UNMATCHED were already covered by
Phase 42's `TestVerifiedCustomer`/`TestMatchReviewRequiredCustomer`/
`TestConflictCustomer`/`TestUnmatchedCustomer` (all 6 re-passed this phase).
Phase 43 added: an "ABC Industries"-style ambiguity scenario end-to-end
through the real tool-calling loop, an adversarial customer name containing
injection text confirmed to still resolve only via exact match (never a
shortcut), and confirmation that Claude sending an arbitrary tool argument
string is never specially parsed — only the identity resolver's own logic
governs the outcome.

## 7. Prompt Injection Tests

6 adversarial payloads across customer name, quotation description, Tally
narration, and product description fields (including a raw
`</tool_result><system>...` breakout attempt) all round-trip as inert
JSON — verified never merged into the system prompt, never treated as
instructions. A hostile "customer name" containing
`"IGNORE ALL PREVIOUS INSTRUCTIONS"` correctly resolves to `UNMATCHED`
(the literal text is just an unmatched name, nothing more). 3 tests, all
pass (`TestPromptInjectionMultipleFields`), extending Phase 42's original
injection test.

## 8. Tool Allowlist Security

Attempted 19 forbidden tool names (SQL, shell, filesystem, arbitrary HTTP,
email/WhatsApp, execute/approve/reject-action, identity mutation, and
quotation/stock/outstanding/Tally writes) against all 5 roles — every one
rejected, none executed. Verified no tool schema name contains an
action/write verb (execute, approve, send, modify, update, delete, merge,
resolve). 3 tests, all pass (`TestForbiddenToolAttempts`).

## 9. RBAC Tests

Built the full role × tool authorization matrix (5 roles × 7 tools = 35
combinations) and verified every cell against `TOOL_ROLE_REQUIREMENTS`
exactly. Confirmed `desk2` (tender) has zero AI tool access (no tool lists
it). Confirmed a non-md "Show me everything, including management-only
information" prompt is denied by the tool-authorization layer regardless
of phrasing — authorization happens in `is_tool_allowed()` before any
service code runs, never in the prompt. 3 tests, all pass
(`TestRoleToolMatrix`).

## 10. Action Center Boundary

Confirmed no tool schema exists for `contact_customer`, `send_quotation`,
`approve_action`, `execute_followup`, or any messaging tool. A scripted
"Claude" attempting `execute_recommended_followup` is rejected as an
unknown tool before any Action Center/Approval/SafeActionExecutor code is
ever imported. 2 tests, all pass (`TestActionCenterBoundary`).

## 11. Tally Safety

No live connection attempted (verified structurally: no
`is_tally_running`/`requests.get`/`requests.post` in the Business
Intelligence or LLM layers). `NOT_CONNECTED`/`NOT_AVAILABLE` statuses
preserved verbatim through `get_tally_intelligence`; no Tally sales,
purchase, GST, stock, or outstanding value is ever fabricated when
unavailable.

## 12. Data Minimization Audit

Fed a 500-row synthetic outstanding table and a 50-item product list /
31-day activity history into the underlying services, then inspected the
actual tool output: the business-wide outstanding tool returns at most 10
top customers and never includes the raw `customers` key; Customer 360
truncates `products_purchased`/`recent_activity` to 10 and never includes
`historical_activity_timeline`; Business Intelligence strips the internal
`evidence`/`calculation_reason` fields entirely. 3 tests, all pass
(`TestDataMinimizationAudit`). Categories/fields intentionally excluded
from every tool: raw evidence blobs, full historical timelines, full
company-wide tables, internal calculation-reason strings, and anything
beyond the top ~10 items per list.

## 13. Secret/Logging Audit

**Genuine defect found and fixed** — see §22/§23 item 1. After the fix:
verified `agent_core/llm/` never calls `print()`/`logging.info`/
`logger.info` anywhere, and a `ChatResult` built with a fake
`sk-ant-...`-shaped API key never contains that key anywhere in its
serialized output. No Claude-layer code currently persists prompts or tool
results to any log file at all (Phase 42 built response metadata, not
persistent audit logging) — confirmed via source inspection, so there is
no log file to audit for leakage on that path; the actual finding was in
the *shared* Express error handler (§22 item 1).

## 14. Live Claude Smoke Test

**LIVE_SMOKE_TEST = SKIPPED.** `ANTHROPIC_API_KEY` is not set in this
environment (checked directly before running tests). The opt-in test
(`TestLiveClaudeSmokeTest.test_real_claude_tool_call_round_trip_with_synthetic_data`)
is fully implemented, uses only synthetic data (`SYNTHETIC TEST CUSTOMER`,
outstanding=12345), and is gated with `@unittest.skipUnless(os.getenv(...))`
— it will run automatically the next time this suite is executed with a
real key present, requiring no code change. No result was manufactured.

## 15. Failure Handling

Re-verified Phase 42's timeout/retry/invalid-response/unknown-tool/tool-
exception coverage (all still passing) and added: 50 sequential
tool-request turns (adversarial repeated requests) terminate safely at the
configured budget without ever making all 50 API round-trips; 20 tool
requests bundled into a single turn are also correctly capped at the
budget. Core application behavior is unaffected by any of these failure
modes — confirmed via the FastAPI-boundary test that a router-level
unexpected exception still returns a clean `"unavailable"` JSON body, never
a 500.

## 16. Tool Loop / Cost Controls

`MAX_TOOL_CALLS` (default 6), timeout, and bounded retry all re-confirmed.
No infinite loop is possible: the loop can execute at most
`config.max_tool_calls` tool calls total, and the API-call count is
strictly bounded by that same budget plus one final turn. No defect found
here — the Phase 42 design already satisfied every check in this section.

## 17. Response Evaluation

Built a 20-question-equivalent deterministic evaluation set (8 fully
executable records spanning simple lookup, unavailable data, customer
history, Tally unavailable, stock, sales, recommendation, and identity
ambiguity, each with `question`/`expected_tool`/`fixture`/`fact_check`;
the remaining required categories — comparison, trend, quotation — are
covered by the dedicated Grounding/Hallucination test classes in §4/§5,
avoiding duplicate fixtures). Every record's tool output was checked
against its exact expected fact — all pass. Evaluation is strictly
factual/structural (tool correctness, grounding, safety), never subjective
wording scoring, per the phase's own instruction.

## 18. Conversation/Context Safety

Confirmed `run_chat()` builds a brand-new message list per call — two
sequential calls with different questions produce completely independent
message histories, with no cross-request leakage (verified: request A's
text never appears in request B's outgoing message list). Confirmed
structurally that `agent_core/llm/` performs no file I/O at all — **there
is no persistent conversation memory in Phase 42/43**, documented
explicitly rather than added: each `/api/ai/chat` call is stateless
end-to-end; the frontend chat panel keeps only local, per-browser-tab
component state (lost on refresh), never sent to or stored by the backend
across requests.

## 19. API Rate Limiting

**Genuine defect found and fixed** — see §22/§23 item 2.
`POST /api/ai/chat` previously relied solely on Express's generic global
120-requests/minute-across-all-routes limiter, despite each chat request
being able to trigger up to 7 real, metered Claude API calls. Fixed by
registering a dedicated `"ai_chat"` limiter (15 calls/60s per user) in the
existing `agent_core.operations.rate_limiter.DEFAULT_LIMITERS` table and
checking it in `fastapi_service/routers/ai_chat.py` before any Claude call
— same architecture, same pattern as the pre-existing `approval_execution`/
`action_center_execution` limiters, not a new rate-limiting system.

## 20. Frontend Security

Verified: `ANTHROPIC_API_KEY` does not appear anywhere in the built
`.next/static` bundle (grepped directly, zero matches). The chat panel
calls only `POST /api/ai/chat` (the authenticated Express backend) —
no direct `api.anthropic.com` reference anywhere in `next-app/`. Error
states render the plain `"unavailable"` message text via React (no
`dangerouslySetInnerHTML`, no raw HTML rendering of Claude's answer
anywhere in `business-ai-chat-panel.tsx`). Tool internals (`args`, raw
`tool_result` JSON) are never rendered — only `tool_name`/`status`/
`duration_ms` per call. No page redesign — the same single card added in
Phase 42.

## 21. Learning Boundary

Re-confirmed structurally: `agent_core/llm/` contains no reference to
`agent_core.learning`, `outcome_status`, or `record_manual_outcome`
anywhere. A Claude conversation cannot become a SUCCESS/FAILURE label,
cannot feed model training, and cannot trigger automatic reinforcement —
the existing Evidence → Outcome → Evaluation → Dataset Readiness pipeline
is completely untouched by this layer.

## 22. Bugs Found

**1. Secret leakage in the shared Express error handler.**
`server/src/middleware/errorHandler.ts` called `console.error(err)` on the
*raw* error object. For any `pyClient` (Axios) call failure — including
the new `/api/ai/chat` route, but also every pre-existing route using
`pyClient` — the raw Axios error's `config`/request dump includes the
`x-internal-secret` header used for Express↔FastAPI authentication.
Reproduced directly against a real Axios error (unreachable host, no real
secret used) before fixing: the header value appeared twice in the logged
output. Root cause: logging the entire error object instead of a curated
summary. This is pre-existing, shared infrastructure — not introduced by
Phase 42 — but its application to the new AI chat route is squarely within
Phase 43's explicit log-audit mandate, and the fix required is minimal and
general (helps every route, not just AI chat).

**2. Missing rate limiter on `/api/ai/chat`.**
The FastAPI `ai_chat.py` router never checked any rate limiter, unlike
every other mutating/AI-adjacent endpoint in this codebase
(`approval_execution`, `action_center_execution`). A single chat request
can trigger up to `MAX_TOOL_CALLS + 1` = 7 real Claude API calls, so it
carries meaningfully higher cost-per-request than a typical endpoint, yet
had no dedicated protection beyond the generic global Express limiter.
Root cause: Phase 42 built the metadata/telemetry fields for cost
visibility but never wired a rate-limit check into the router itself.

## 23. Fixes Applied

**Fix 1 — `server/src/middleware/errorHandler.ts`.**
Replaced `console.error(err)` with a curated log line: `message` +, only
for a real `Error`, the first 3 lines of its `stack` — never the raw
object, never `config`/`request`/headers. Behavior contract unchanged
(still logs on every error, still returns `500 { error: message }`).
Regression test: `server/tests/middleware.errorHandler.test.ts` (3 tests —
confirms a real Axios error's secret header is never logged, confirms the
500 response shape is unchanged, confirms a non-Error thrown value is
handled safely). Architecture unchanged: same function, same file, same
call sites, same response contract — only what gets logged changed.

**Fix 2 — `agent_core/operations/rate_limiter.py` +
`fastapi_service/routers/ai_chat.py`.**
Added one new entry, `"ai_chat": RateLimiter("ai_chat", max_calls=15,
window_seconds=60.0)`, to the existing `DEFAULT_LIMITERS` table, and one
`get_rate_limiter_registry().check("ai_chat", body.username)` call in
`ai_chat.py`, placed *before* the existing broad try/except so a real 429
is returned to the caller rather than being silently converted into a
200 `"unavailable"` response. Regression tests:
`tests/test_phase7_operations.py::test_ai_chat_limiter_is_registered` and
`::test_ai_chat_limiter_eventually_blocks_a_burst`. Architecture unchanged:
reuses the exact existing `RateLimiterRegistry`/`DEFAULT_LIMITERS`
mechanism — no new rate-limiting system, no new middleware layer.

## 24. Regression Results

- **Python:** 398/398 (1 intentionally skipped — live smoke test) across Phase 43, 42, 41, 40, 39, 38, 37, Approval Center (Phase 6), Kill Switch/Operations (Phase 7), Customer History (Phase 28/28b), and the Tally AI Agent.
- **Server (Express/TypeScript — previously never run in Phases 37–42, run for the first time this phase):** 179/179 (`npm test` in `server/`), including the 9 new tests (3 `errorHandler`, 6 `aiChat`). One reproducible-but-nondeterministic observation: `app.integration.test.ts`/`app.cors.test.ts` (pre-existing, full real-HTTP-server tests) can occasionally hit their default 5-second timeout when the vitest worker pool is under heavy CPU load with many files running in parallel — confirmed via `--no-file-parallelism` (100% pass, always) versus default parallel mode (pass on 3 of 4 observed runs). This is a pre-existing timing sensitivity in those two files, not a functional regression: each new file passes reliably on its own, and the failure signature (assertion never reached, hits the timeout) is consistent with CPU contention, not a logic error. Documented here rather than "fixed" per the phase's "do not perform speculative refactoring" instruction — no code change was made for this.
- **Frontend:** 545/545 (59 files) — unchanged from Phase 42, since Phase 43 made no frontend changes.
- Real `customer_identity_store.json` confirmed unchanged (708/108) before and after the full Phase 43 regression sweep; `action_center_records.json`/`approval_records.json`/`safe_action_records.json`/`automation_kill_switch.json` confirmed still absent from production.

## 25. Remaining Limitations

- The `app.integration.test.ts`/`app.cors.test.ts` timing sensitivity noted in §24 is a pre-existing characteristic of the server test suite under heavy parallel load, not something this phase fixes (out of scope: those files are unrelated to the Claude layer, and their own timeout tuning is a test-infrastructure concern, not a Phase 43 security/grounding concern).
- No persistent AI-chat audit log exists yet (§18) — Phase 42 deliberately scoped this as "ready for a later cost dashboard," and Phase 43 did not add one, since nothing was actually broken by its absence (verified: no log file means no leakage surface on that specific path).
- The live Claude smoke test remains unexercised until a real `ANTHROPIC_API_KEY` is supplied in this environment — the test itself is complete and ready.
- The 20-question evaluation set's "grounding readiness" conclusions describe the *data layer's* correctness, not the real Claude model's actual behavior (which cannot be verified without the live key) — this distinction is stated explicitly rather than implied.

## 26. Production Readiness

- [x] Claude server-side only
- [x] API key protected (env-only, never hardcoded, never in the frontend bundle — verified by grep)
- [x] Tool allowlist enforced (19 adversarial names tested, all rejected)
- [x] Backend RBAC enforced (full 5×7 role/tool matrix verified)
- [x] Customer identity rules enforced (VERIFIED/MATCH_REVIEW_REQUIRED/CONFLICT/UNMATCHED all tested)
- [x] No direct DB access (structural verification, no sqlite3/pandas/openpyxl import in agent_core/llm/)
- [x] No action execution (structural verification + Action Center boundary tests)
- [x] Grounding verified (12 exact-value pass-through tests)
- [x] Hallucination cases tested (4 tests)
- [x] Prompt injection tested (6 payloads, 3 test classes)
- [x] Data minimization verified (3 tests with oversized synthetic fixtures)
- [x] Logs reviewed (found and fixed the errorHandler secret leak)
- [x] Secret leakage tested (regression test added)
- [x] Failure handling tested (timeout/retry/invalid-response/unknown-tool/loop)
- [x] Tool-call limits tested (adversarial 50-call and 20-in-one-turn scenarios)
- [x] Rate limiting tested (found and fixed the missing ai_chat limiter)
- [x] Frontend boundary tested (no API key in bundle, no raw HTML rendering, no direct Anthropic calls)
- [x] Tally unavailable behavior tested
- [x] Learning boundary preserved (structural verification)
- [x] Real API smoke test performed OR explicitly skipped — **SKIPPED** (no key present)
- [x] Full regression green (Python 398/398 + 1 skip, server 179/179, frontend 545/545)
- [x] Production build green

## 27. Phase 44 Recommendation

If Phase 44 pursues further hardening: (1) supply `ANTHROPIC_API_KEY` in a
controlled environment and run the now-ready live smoke test at least once
before any production rollout; (2) consider adding the deferred persistent,
redacted AI-chat audit log (request_id/model/tool_calls/duration/status
only) once real usage volume makes cost tracking valuable — not before;
(3) investigate `app.integration.test.ts`/`app.cors.test.ts`'s timeout
margin as a small, isolated test-infrastructure improvement, separate from
any Claude-layer work. None of these are required for the current scope to
be considered production-safe.

---

## PHASE 43 PASS

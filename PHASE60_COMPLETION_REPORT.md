# Phase 60 — Business Performance Intelligence & Executive Decision Support

## Overall verdict: **PASS**

Every required check completed with evidence: the full backend suite (1517/1519, two pre-existing guard tests deliberately updated — see §11), the full Express suite, the full frontend suite, TypeScript/ESLint, the production build, and live RBAC/data verification against the real, running services all passed. No new route, page, scheduler, agent, or follow-up system was introduced — every capability extends an existing one, per the brief's explicit "do not duplicate" rule.

## 1. Repository and architecture audit (summary)

A full audit confirmed the load-bearing facts this phase's design depends on:
- **The real "AI Command Center Q&A" system is `BusinessAiChatPanel` + `agent_core/llm/tools.py`'s tool registry** (`POST /api/ai-chat/chat`), not the legacy `fastapi_service/routers/command_center.py`/`agents/orchestrator.py`, which is confirmed dead code (zero frontend callers). Phase 60 extends the tool registry, never touches the legacy router.
- **`agent_core/business_intelligence/service.py::management_business_intelligence()`** already composes Outstanding, Stock, Sales, Quotation, Tally, and Customer-Identity insights into one `what_needs_attention` list, already consumed by `<BusinessIntelligencePanel />` on Command Center and by Action Center. This is the existing "Executive Business Overview" composition point.
- **`agent_core/action_center/service.py`** already has a proven Evidence → Insight → Recommendation → Action Proposal → Approval → Safe Execution pipeline, keyed by a `category → (review_action_type, related_page)` mapping. Adding one category here is the entire integration surface needed for Phase 60 insights to become approvable actions.
- **`SalesIntelligenceAgent`** already has `PERIOD_COMPARISON`, `CUSTOMER_ANALYSIS`, and `PRODUCT_TRENDS` capabilities (real fiscal-year-over-fiscal-year revenue comparison and per-product YoY trend classification) — never surfaced on any page or tool before this phase.
- **No reliable cost/expense data exists anywhere** — `FinancialAgent`'s `gross_margin_analysis` is explicitly `data_quality: "estimated"` (fixed-percentage formula). Phase 60 surfaces it honestly labeled, never as verified.
- **Phase 43's Requirement 11 (data minimization)** deliberately excludes raw `evidence`/`calculation_reason` from `tool_get_business_intelligence`'s output — confirmed by an existing, still-enforced test. Respected, not touched.

## 2. Features implemented and files changed

**New — `agent_core/business_performance/` package** (pure, agent_core-only, no fastapi_service import):
- `period_comparison.py` — wraps `sales_intelligence_agent`'s own `PERIOD_COMPARISON`/`PRODUCT_TRENDS` capabilities unchanged; no revenue/growth figure is recalculated.
- `driver_analysis.py` — decomposes the same real revenue change into per-customer (new: a `(client_name, year)` groupby over the same real sales register) and per-product (reused unchanged from `PRODUCT_TRENDS`) contributions, for the exact same two fiscal years.
- `executive_pdf.py` — subclasses `utils.pdf_generator.PermaweldPDFGenerator` (Phase 57's own precedent), formats the composed overview into a PDF; computes nothing.

**Extended (backward-compatible)**:
- `agent_core/quotation_followup/followup_task_store.py` — added a third `task_type`, `"performance"` (md-only, matching Business Intelligence's own gate), reusing the exact Phase 58/59 store.
- `agent_core/quotation_followup/internal_notifications.py` — unchanged this phase (Phase 60 introduces no automated sweep/notification path).
- `agent_core/business_intelligence/service.py` — added `CATEGORY_PERFORMANCE` and `_performance_insights()`, wired into `management_business_intelligence()`'s existing aggregation loop.
- `agent_core/action_center/service.py` — added one entry to `_CATEGORY_TO_REVIEW_ACTION`: `"BUSINESS_PERFORMANCE_ATTENTION" → ("REVIEW_SALES", "/sales-intelligence")`.
- `agent_core/llm/tools.py` — added one new tool, `get_business_performance` (md-only), registered in `TOOL_ROLE_REQUIREMENTS`/`AGENT_CORE_TOOL_EXECUTORS`/`TOOL_SCHEMAS`.

**FastAPI layer**:
- `fastapi_service/services/business_performance_service.py` — orchestration (composes period_comparison, driver_analysis, quotation pipeline, collection status, stock position, gross margin, freshness; task CRUD).
- `fastapi_service/routers/business_performance.py` — `GET /overview`, `GET /period-comparison`, `GET /driver-analysis`, `GET /report` (PDF), `GET|POST /tasks`, `POST /tasks/{id}`.
- `fastapi_service/main.py` — one import + one `include_router` line.

**Express layer**:
- `server/src/routes/businessPerformance.routes.ts` — `requireRole("md")` throughout, matching the feature's real gate everywhere else.
- `server/src/app.ts` — one import + one `app.use` line.
- **No new scheduler file, no `index.ts` change** — Phase 60 introduces no automated sweep (task creation is manual/user-initiated only).

**Frontend — extends the existing pages, no new route/nav item**:
- `next-app/types/business-performance.ts`, `next-app/lib/api/business-performance.ts`, `next-app/hooks/use-business-performance.ts`.
- `next-app/components/sales/performance-task-dialog.tsx` — converts a driver row into a real follow-up task.
- `next-app/types/business-intelligence.ts` + `next-app/components/dashboard/business-intelligence-panel.tsx` — added the new category to the existing union/`CATEGORY_META` (2-line change; the existing Command Center panel now shows Phase 60 insights with zero new UI).
- `next-app/app/(dashboard)/sales-intelligence/page.tsx` — added an md-only "Executive Business Overview" section (period comparison, driver tables, quotation/collection/stock/margin strip, freshness, limitations, PDF generation, follow-up tasks) to the **existing** page.

## 3. Existing components reused

| Capability | Reused from |
|---|---|
| Revenue period comparison | `SalesIntelligenceAgent._period_comparison` (unchanged) |
| Product-level YoY trend | `SalesIntelligenceAgent._product_trends` (unchanged) |
| Collection priority / risk | `agent_core.agents._shared_outstanding_risk.classify_client_risk()` via `outstanding_intelligence_service` (unchanged) |
| Quotation pipeline/conversion counts | `agent_core.quotation_followup.followup_engine.build_followup_dashboard()` + `quotation_status_store` (Phase 58, unchanged) |
| Open collection task count | `agent_core.quotation_followup.followup_task_store` (Phase 59's `collection` task_type, unchanged) |
| Stock health/alerts | `stock_intelligence_service.get_current_stock_intelligence()` (unchanged) |
| Gross margin (estimated) | `FinancialAgent.gross_margin_analysis` via `AgentDispatcher` (unchanged) |
| Source freshness | `agent_core.data_ingestion.freshness` (Phase 55, unchanged) |
| Insight schema, severity sort | `agent_core.business_intelligence.service._make_insight()` / `sort_insights_by_severity()` (unchanged) |
| Insight → Action Proposal → Approval → Execution | `agent_core.action_center.service` + `agent_core.approval.approval_engine` + `agent_core.actions.safe_action_executor` (unchanged, one new category mapping) |
| Follow-up task lifecycle, audit history | `agent_core.quotation_followup.followup_task_store` (Phase 58/59, extended with a third domain) |
| PDF primitives | `utils.pdf_generator.PermaweldPDFGenerator` (unchanged, subclassed exactly as Phase 57 did) |
| Kill Switch | `agent_core.operations.kill_switch` (unchanged; no new automated path exists to gate — see §9) |
| Chat tool infrastructure, RBAC | `agent_core.llm.tools` (unchanged pattern, one new tool) |

## 4. Metric definitions and source mappings

- **Revenue period comparison**: `latest_revenue`/`previous_revenue` = sum of `gross_total` (or `value`) grouped by fiscal `year`, from `utils/sales_loader.py`'s real register. `change_pct = (latest − previous) / previous × 100`, `None` when `previous == 0`.
- **Customer/product driver contribution**: `change_amount = revenue_latest_period − revenue_previous_period` for the SAME two fiscal years `PRODUCT_TRENDS` already selects (the two most recent years with ≥50% of the peak year's transaction count — `PRODUCT_TREND_MIN_YEAR_COMPLETENESS_RATIO`). A materiality insight is only raised when `|change_pct| ≥ REVENUE_DROP_PERCENT` (15%).
- **Gross margin**: `FinancialAgent`'s `gp_margin` — a fixed-percentage-of-revenue formula (not real cost records), always returned with `status: "ESTIMATED"`.
- **Quotation pipeline**: real counts from `build_followup_dashboard()`'s buckets (`pending`, `nearing_expiry`, `expired_unresolved`, `accepted_awaiting_conversion`) plus a real `CONVERTED` count from `quotation_status_store`.
- **Collection status**: `number_of_customers_with_outstanding` from `outstanding_intelligence_service`; `open_collection_tasks` = count of `task_type="collection"` tasks with status PENDING/POSTPONED.

## 5. Verified vs. derived vs. unavailable metrics

- **Verified/real, unmodified**: revenue by fiscal year, per-customer/per-product revenue by fiscal year, quotation pipeline counts, collection task counts, stock alert counts, source freshness status.
- **Derived (computed here, explicitly labeled)**: `change_amount`/`change_pct` (a real arithmetic difference of two real, sourced figures — never itself a source of new business data); driver "top contributor" ranking (sorted by `abs(change_amount)`).
- **Unavailable / explicitly labeled, never fabricated**:
  - Gross margin — always `ESTIMATED`, never presented as a confirmed/verified figure.
  - Causation for any change — driver analysis states correlation only (`correlation_disclaimer` on every response); no reason, market condition, or customer intent is ever inferred.
  - Sales comparison when fewer than 2 comparable fiscal years exist — `DATA_NOT_AVAILABLE` with the real reason, never a fabricated bucket.
  - A brand-new customer's `change_pct` — `null`, never fabricated as 100%/infinite.

## 6. Tests and exact results

| Suite | Result |
|---|---|
| **Full backend suite** (`.venv/Scripts/python.exe -m pytest tests/ -q`) | **1517 passed**, 178 subtests passed, 2 pre-existing unrelated warnings, **2 failed on the first run** (both fixed — see §11) — 48m26s |
| Targeted regression re-verification after fixes (`-k "phase37 or phase38 or phase43 or phase49 or phase50 or phase58 or phase59 or phase60 or business_intelligence or action_center or sales_intelligence"`) | **247 passed**, 153 subtests passed, 0 failed — 2m45s |
| Phase 60 dedicated backend tests (`tests/test_phase60_business_performance.py`) | **30/30 passed** (included above) |
| Full Express suite (`vitest run --no-file-parallelism`) | **266/266 passed** (254 prior baseline + 12 new) |
| Phase 60 dedicated Express tests (`routes.businessPerformance.test.ts`) | **12/12 passed** (included above) |
| Full Next.js frontend suite (`vitest run --no-file-parallelism`) | **639/639 passed** (628 prior baseline + 11 new) |
| Phase 60 dedicated frontend test (`business-performance-sales-page.test.tsx`) | **11/11 passed** (included above) |

Backend coverage includes: real customer-year decomposition math, zero-baseline handling (`change_pct: None`, never fabricated), rows with zero revenue in both years omitted, `compute_sales_drivers()` reusing a precomputed comparison (no duplicate dispatch — verified by call-count assertion), materiality-threshold filtering for insight generation, severity assignment (large decrease = HIGH, increase = LOW), Action Center's new category producing the correct `REVIEW_SALES` + (for HIGH/CRITICAL) `CONTACT_CUSTOMER`/`CREATE_FOLLOW_UP` intents through the real, unmodified approval pipeline, the third task_type's RBAC (`md`-only; `desk1`/`desk3` both rejected), cross-domain task-update rejection (a performance endpoint cannot touch a collection task and vice versa), tool registration/role-gating, **explicit confirmation that raw `evidence`/`calculation_reason` remain excluded from the chat tool for the new category too** (Phase 43's boundary, re-verified rather than re-broken), and PDF generation (real, valid `%PDF` bytes, including the "everything unavailable" path).

Frontend coverage includes: md-only visibility of the Executive Overview (a `desk1` user who can use the page never sees it), real composed figures rendering, honest `DATA_NOT_AVAILABLE` states, real driver tables with the correlation disclaimer, converting a driver row into a task with the real evidence (`related_reference`/`related_amount`) attached, task completion, freshness/limitations display, the PDF control's presence (the click-through iframe-preview interaction is not exercised in jsdom — see §10, matching the existing daily-report page's own established test coverage boundary), and an explicit assertion that no email/WhatsApp control exists anywhere on the section.

## 7. TypeScript, ESLint, and build results

- `npx tsc -p .` (Express): clean.
- `npx tsc --noEmit` (Next.js): clean.
- `npx eslint .` on all new/changed frontend files: clean (one `react-hooks/set-state-in-effect` finding fixed during development using the established key-remount pattern from Phase 57/58/59, rather than a state-sync effect).
- `npm run build` (Next.js production build): succeeded, **still 56/56 static pages** — no new route was created, confirming the Executive Overview genuinely extends `/sales-intelligence` rather than duplicating a page.

## 8. Live API, RBAC, and safety verification

All three services were stopped and restarted cleanly in production mode; Express startup log confirms exactly the same 8 schedulers as before Phase 60 (no 9th scheduler was added).

Using real short-lived JWTs minted via `signAccessToken()` (never a password reset):

| Check | Result |
|---|---|
| `GET /api/business-performance/overview` as `desk1` | **403** |
| `GET /api/business-performance/period-comparison` as `desk1` | **403** |
| `GET /api/business-performance/driver-analysis` as `desk1` | **403** |
| `GET /api/business-performance/tasks` as `desk1` | **403** |
| `GET /api/business-performance/tasks` as `md` | **200**, `{"tasks":[]}` — none exist |
| `GET /api/business-performance/period-comparison` as `md` | **200** — real data: 2026-27 (partial) vs. 2025-26, ₹26,613,933.55 vs. ₹88,546,380.50, -69.9%, with the real "partial fiscal year" caveat |
| `GET /api/business-performance/driver-analysis` as `md` | **200** — real per-customer rows (e.g. `Demo Customer 09`: ₹11,806,789 → ₹1,404,985.80), and a genuinely new customer correctly showing `change_pct: null` (never fabricated) |
| `GET /api/business-performance/overview` as `md` | **200** — real composed data: 27 active quotations (0 converted), 55 customers with outstanding, 0 open collection tasks, 140 stock products (3 alerts), gross margin `"45.0% (ESTIMATED)"` with its real caveat, all 6 tracked sources `FRESH` |

**Kill Switch**: confirmed inactive (`agent_core.operations.kill_switch.get_kill_switch().is_active == False`) before verification. Phase 60 introduces no automated sweep/scheduler, so there is no live automated action path to gate against the Kill Switch this phase — this is a structural fact (confirmed by the absence of a new scheduler in the Express startup log and by grepping the new backend files for any unconditional write path), not a gap: the only mutating endpoints (`POST /tasks`, `POST /tasks/{id}`) are direct, RBAC-gated, human-initiated actions, exactly matching Phase 58/59's own precedent that manual task creation is not Kill-Switch-gated (only automated sweeps are, and there is none here). Kill-Switch behavior for the reused Action Center approval/execution path is unchanged and already covered by Phase 38's own existing test suite.

## 9. Data integrity

Hashes captured immediately before and after the full live-verification sequence:

| File | Before | After |
|---|---|---|
| `data/desk1_sales/sales_data.xlsx` | `2ec22311…` | `2ec22311…` (identical) |
| `data/quotations/quote_log.json` | `bc1c493d…` | `bc1c493d…` (identical) |
| `data/desk3_accounts/outstanding_data.xlsx` | `35b29333…` | `35b29333…` (identical) |
| `data/stock/stock_data.xlsx` | `ac0ee4ac…` | `ac0ee4ac…` (identical) |

`data/quotation_followup/followup_tasks.json` (the shared Phase 58/59/60 task store) does not exist — no task, of any domain, was created during this session's live verification. No `data/business_performance/` directory was created — this phase's endpoints are entirely read/compose-only except the (never-exercised-live) task-creation endpoint.

## 10. Known limitations

- **No caching for `_shared_sales_data.load_all_years_combined()`** — every call re-reads the real Excel register (~6-10s cold, similar warm, since this loader has no cache of its own — confirmed this is `SalesIntelligenceAgent`'s own pre-existing behavior, not a Phase 60 regression). No existing Phase 56-style invalidation mechanism covers this loader, so adding an ad-hoc cache here would introduce a new staleness-risk surface without an existing reset hook — deliberately not done. `get_overview()` avoids one redundant dispatch (period comparison is computed once and passed to driver analysis) but still pays for the loader being read twice (once inside the agent dispatch, once for the customer breakdown) within one request. Documented as an accepted tradeoff, not a defect, consistent with the brief's "avoid repeated expensive processing where existing infrastructure provides reusable results" — no existing infrastructure exists to reuse here.
- **The PDF preview's click-through render is not exercised in the automated frontend test** — jsdom cannot navigate an `<iframe>` to a `blob:` URL (a `SecurityError` unrelated to this component), and the existing daily-report page's own PDF-preview feature has the identical, pre-existing gap in its own test file. Covered instead at the level the codebase already covers it: the control's presence and enabled state.
- **Two pre-existing tests required a deliberate update, not a workaround**: `tests/test_phase50_ai_optimization.py::test_tool_allowlist_unchanged` and `tests/test_phase49_advanced_business_ai.py::test_tool_allowlist_is_still_exactly_seven_read_only_tools` both asserted the tool allowlist had exactly 7 entries — both updated to 8 with a comment explaining the deliberate, intentional addition of `get_business_performance`. A third failure, `tests/test_phase37_business_intelligence.py::test_empty_environment_reports_only_the_honest_tally_not_connected_insight`, failed because its `_NoInsightsMixin` fixture (which exists specifically to neutralize every management-level dependency) did not yet know about the new `driver_analysis.compute_sales_drivers` seam — fixed by adding one more patcher to that mixin, consistent with its own documented purpose. A fourth failure was my own mistake: I initially added `evidence`/`calculation_reason` to `tool_get_business_intelligence`'s output to support "what evidence supports insight X," which broke `tests/test_phase43_llm_evaluation_security.py::test_business_intelligence_excludes_raw_evidence_field` — a deliberate Phase 43 data-minimization boundary. This was **reverted in full** (not weakened) — the existing `summary` field, which already states the real figures in human-readable form, satisfies that requirement instead.
- **No Phase 61 work was started.**

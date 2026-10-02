# Phase 65 Completion Report — Advanced AI Business Intelligence & Proactive Decision Support

## 1. Audit summary

A forked, read-only audit (kept out of this session's main context, findings
verified directly afterward) established, before any code was written:

- **Unified AI Business Assistant**: 11 Claude tools existed going into this
  phase (9 original `get_*` tools plus Phase 64's `get_automation_status`
  and `control_automation`). Bounded conversational history (last 10
  messages / 5 turn-pairs) already threads through both text and voice via
  one shared `ask_business_question()` entrypoint.
- **Forecasting**: `agent_core/agents/forecasting_agent.py`'s `ForecastingAgent`
  was already fully built and tested (Phase 4) — every forecast already
  states its own method, data period, freshness, confidence, and
  limitations, and already refuses to present an estimate as guaranteed.
  It was simply **unreachable from chat/voice** — no Claude tool wrapped
  it. That is a pure wire-up gap, not a forecasting-logic gap.
- **"Identify meaningful changes"**: `business_intelligence/service.py`'s
  `_performance_insights()` (Phase 60) already does exactly this for sales
  (per-customer/per-product revenue-shift detection against a documented
  threshold, with evidence and a stable, duplicate-safe insight identity).
  It does **not** cover outstanding or stock — a genuine, scoped gap.
- **Cash-flow projection**: `get_collection_intelligence` (Phase 63)
  already provides near-term cash visibility bucketed by due date — this
  phase does not duplicate it.
- **Customer intelligence**: Customer 360 already aggregates sales/
  outstanding/quotation history and a full dated timeline per canonical
  customer, but no inactivity/decline classification or purchasing-trend
  layer existed on top of it, and no threshold for either was defined
  anywhere in the codebase — a genuine, scoped gap requiring an explicit,
  documented number (the user supplied: 90 days).
- **Inventory reorder forecasting**: `PHASE11_SMART_FEATURE_ROADMAP.md`
  already and correctly marks true reorder-quantity forecasting as
  blocked — no minimum-stock-level field exists anywhere in the source
  data. Not reopened this phase.
- **A real, live bug, found while confirming the outstanding/stock change
  data actually existed**: see §2.

## 2. A real bug found and fixed: daily snapshot store cwd path defect

While confirming that `agent_core.snapshots.snapshot_comparison.build_daily_comparison()`
had real historical data to compare, `agent_core/snapshots/daily_snapshot_store.py`
was found to have the **exact same class of defect Phase 45 already found
and fixed once** for `agent_core/customer_identity/store.py`: `DEFAULT_STORE_DIR`
was a bare relative `Path("data") / "agent_reports"`, resolved against the
*importing process's* cwd. The real FastAPI service runs with
`cwd=fastapi_service/`, so every real daily snapshot capture was silently
writing into `fastapi_service/data/agent_reports/daily_snapshots.json`
instead of the repo-root `data/agent_reports/` every test, and any
repo-root-run code, actually reads from.

Confirmed live, not theoretical: a real 2026-10-02 snapshot (real
outstanding ₹1,75,34,732.53, 140 products, real sales figures) was sitting
in the misplaced file. This was surfaced to the user directly (not
silently fixed) because it is exactly the kind of data-integrity question
"stop and ask" exists for. With explicit approval:

- `daily_snapshot_store.py`'s `DEFAULT_STORE_DIR` anchored to this file's
  own location (`parents[2] == repo root`), matching `customer_identity/store.py`'s
  existing fix exactly.
- The one real orphaned snapshot copied (not moved — the original is left
  in place, untouched) into the correctly-anchored location, so it is not
  lost and `build_daily_comparison()` has it available.
- A new regression test class (`TestDailySnapshotStorePathIsCwdIndependent`,
  3 tests) added, mirroring `test_phase45_real_data_pilot.py`'s own
  pattern exactly — including a subprocess test that reproduces the real
  failure mode (`cwd=fastapi_service/`) and confirms the fix resolves to
  the repo-root file regardless.

This is a code-only fix. It only takes effect on the next normal restart
of the live service — no restart was performed this session.

## 3. What was implemented

### 3.1 Proactive Business Analyst — outstanding/stock change insights

`agent_core/business_intelligence/service.py::_snapshot_change_insights()`
(new) turns the real day-over-day `percentage_change` that
`build_daily_comparison()` already computes (comparing the two most
recently captured Daily Snapshots) into insights, using the exact same
`_make_insight()` / threshold-gated builder pattern `_performance_insights()`
already established for sales — no new comparison calculation, only a
materiality-threshold wrapper. New, user-specified thresholds in
`agent_core/config/monitoring_thresholds.py`: `OUTSTANDING_CHANGE_PERCENT = 15.0`,
`STOCK_COUNT_CHANGE_PERCENT = 15.0` (matching the existing `REVENUE_DROP_PERCENT`
bar sales already uses, for one consistent materiality standard). Severity
is direction-aware (a rising outstanding total or rising low/out-of-stock
count is the adverse direction; a falling one is reported at lower
severity, never silently dropped). Wired additively into the existing
`management_business_intelligence()` aggregation — no new scheduler, no
new store; honestly contributes zero insights (never a guess) until at
least two daily snapshots exist. Sales day-level change is deliberately
**not** duplicated here — `_performance_insights()` already covers sales
via a different (fiscal-year) comparison.

### 3.2 Advanced Forecasting — `get_forecast` Claude tool

A thin wire-up of the existing `ForecastingAgent` into the tool registry
(`agent_core/llm/tools.py::tool_get_forecast`), md-only (matching the
agent's own `allowed_roles=["md"]` registration), via the same
`_dispatch_agent()` path every other agent-backed tool already uses. Every
sub-forecast's `status`, `method`, `data_period`, `data_freshness`,
`confidence`, and `limitations` are passed through completely unmodified
— never summarized away or re-labeled as more certain than the agent
itself states. Accepts an optional `capabilities` array (validated against
the agent's own 4 known capability strings); invalid input is rejected
with `INVALID_ARGS`, never crashed on.

### 3.3 AI Decision Support — system prompt framing

A new paragraph in `agent_core/llm/system_prompt.py`'s `BASE_SYSTEM_PROMPT`
instructs Claude to structure decision-support answers around the
*existing* OBSERVED FACT / REASONABLE INTERPRETATION / UNKNOWN CAUSE
discipline (Phase 49) rather than introducing a second reasoning
framework: present observed facts with source and period, name realistic
alternatives, state assumptions/trade-offs as interpretations (never
certainties), estimate a financial impact *only* when traceable to a real
tool result (otherwise say plainly it cannot be estimated), explicitly
distinguish a CALCULATED outcome from a HYPOTHETICAL one, and frame the
whole answer as information for the user's decision, never as an action
already taken. No new tool or calculation service was added for this —
decision support is built entirely from tools that already existed before
this phase (sales, outstanding, stock, collection, forecast).

### 3.4 Customer Intelligence — inactivity + purchasing-trend classification

`agent_core/customer_history/profile.py::classify_customer_activity()`
(new) computes, from the exact same merged timeline
`compute_metrics_from_timeline()` already uses (no new data source):

- **Inactivity**: `DEFAULT_THRESHOLDS.CUSTOMER_INACTIVITY_DAYS` (90, user-specified)
  days with no recorded SALE event → `INACTIVE`, else `ACTIVE`. A customer
  with no sale events at all is honestly `DATA_NOT_AVAILABLE`, never
  guessed either way.
- **Purchasing-frequency trend**: reuses the *exact* existing
  `DISPATCH_TREND_MIN_EVENTS` / `DISPATCH_TREND_CHANGE_PERCENT` thresholds
  and split-the-window-at-its-midpoint method
  `agent_core/stock_intelligence/dispatch_trends.py` already uses for
  product dispatch trends — the same "is there enough evidence, and how
  much change counts as real" question, asked of customer sale dates
  instead of product dispatch dates. A customer below the confidence floor
  is `DATA_NOT_AVAILABLE`.

Wired into `customer_360.py`'s existing output as a new `activity_classification`
field, and surfaced through the existing `get_customer_360` tool (schema
description updated) — no new tool, no new page, no new follow-up-creation
path. Evidence-based follow-up suggestions for an inactive customer are
left to the user/Claude to request through the **existing** quotation/collection
follow-up task system (Phase 58/59) rather than this phase inventing a
second follow-up pathway.

### 3.5 Context-aware text and voice — tone

A new paragraph in the system prompt: soft, polite Indian English
throughout, addressing the user respectfully as "Sir" where a form of
address is natural (not mechanically on every sentence), and asking a
brief clarifying question whenever a request — especially by voice — is
ambiguous. Applies to both channels via the existing `build_system_prompt()`
(verified: both `channel="text"` and `channel="voice"` outputs contain it).
No new voice pipeline, no voice-history training, no Gmail.

## 4. Deliberately deferred (genuine gap, judged out of this phase's scope)

**Executive Intelligence (Phase 6)**: the Phase 57 PDF/email daily report
(`agent_core/daily_reporting/report_engine.py::compute_daily_report()`)
covers outstanding and stock sections with exceptions/freshness, but does
**not** include pending approvals or follow-up actions — a genuine gap
against this phase's ask. Not implemented: extending the report engine's
return shape would cascade into PDF template changes and email-body
formatting changes to the production report-sending pipeline, which this
phase's audit judged a larger, separate change than "smallest coherent
improvement" warrants without a specific request to touch that pipeline.
`management_business_intelligence()` (now carrying this phase's new
outstanding/stock insights) and `get_automation_status` (Phase 64, pending
approvals count) already give Claude — and therefore both chat and voice —
access to the same underlying information today, so the *capability* gap
is smaller than the *PDF report* gap.

## 5. Testing — exact results

No real email/WhatsApp was sent, no authoritative business data file was
modified by any test, and no live financial record was touched — every
store used an explicit `tmp_path`/isolated instance; the one real data
change this phase made (§2) was a reviewed, approved, one-time file copy
outside the test suite.

| Suite | Result |
|---|---|
| New `tests/test_phase65_proactive_intelligence.py` | **32 passed** (5 path-fix regression, 8 snapshot-change insight, 8 customer activity classification, 7 get_forecast tool, 6 system-prompt — including 4 subtests) |
| `test_phase37/38/40/41/47/60` (business_intelligence regression) | **157 passed** |
| `test_phase49/50/52` (tool-registry + system-prompt guards, after bumping the intentional-tool-count baseline 11→12) | **51 passed** |
| `test_smart_phase2/3/4` (daily snapshot / outstanding / stock intelligence regression, after the path fix) | **78 passed** |
| Full `pytest tests/` (every phase, 1–65) | **1667 passed, 182 subtests passed, 0 failed** (69:14) — up from the pre-Phase-65 baseline of 1635 passed/178 subtests by exactly the 32 new tests this phase added; zero regressions anywhere in the suite |

## 6. Live-verified vs. mocked

**Live-verified** (real data, this environment): `tool_get_forecast` against
the real `forecasting.py`/SQLite sources (correctly reported `STALE_DATA`
and `HEURISTIC_FORECAST` where the real data warrants it — never
overstated as current); `classify_customer_activity` against a real
VERIFIED customer (ITC LIMITED — CHENNAI: correctly `INACTIVE`, 199 days
since last recorded sale, real `STEADY` purchasing trend from 9 real sale
dates); the daily-snapshot path fix (subprocess-level, real `cwd=fastapi_service/`
reproduction); `management_business_intelligence()` end-to-end against
real data (20 real insights, 0 snapshot-change insights — correctly
honest, since only one real daily snapshot exists in this environment
today, so a day-over-day comparison correctly reports insufficient
history rather than a fabricated one).

**Mocked only**: the actual threshold-crossing behavior of
`_snapshot_change_insights()` (synthetic two-snapshot fixtures, since real
production history is currently only one day deep) and
`classify_customer_activity()`'s INACTIVE/trend-classification boundary
cases (synthetic timelines, for determinism). No live Claude conversation
was exercised (no API key in this environment, same limitation every
prior phase's report has stated).

## 7. Known limitations

- Outstanding/stock change insights will report zero findings in the live
  system until the (now correctly path-anchored) snapshot scheduler
  accumulates a second real daily snapshot — by design, never a guess.
- The Phase 57 PDF/email daily report does not yet include pending
  approvals/follow-ups (§4) — deliberately deferred, not forgotten.
- No live Claude/voice conversation was exercised end-to-end this session.
- `get_forecast`'s underlying sources (`data/permaweld.db`) remain
  on-demand-sync-only, same limitation `ForecastingAgent` already
  disclosed before this phase — not something this phase could or should
  change.

## 8. Files changed

10 files: 1 new (`tests/test_phase65_proactive_intelligence.py`), 9
modified (`agent_core/business_intelligence/service.py`,
`agent_core/config/monitoring_thresholds.py`,
`agent_core/customer_history/profile.py`,
`agent_core/customer_identity/customer_360.py`,
`agent_core/llm/system_prompt.py`, `agent_core/llm/tools.py`,
`agent_core/snapshots/daily_snapshot_store.py`,
`tests/test_phase49_advanced_business_ai.py`,
`tests/test_phase50_ai_optimization.py`), plus the roadmap and this
report. One gitignored data file was corrected outside version control
(§2). No TypeScript/Express/frontend file was touched this phase.

## 9. Roadmap update

`PHASE11_SMART_FEATURE_ROADMAP.md`: new row I10, marked DONE (Phase 65),
noted as not among the original 52 audited candidates.

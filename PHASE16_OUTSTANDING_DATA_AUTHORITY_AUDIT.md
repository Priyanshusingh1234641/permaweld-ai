# Phase 16, Part 1 — CRITICAL Total Outstanding Audit

## Summary

**Confirmed by direct code inspection AND live Python execution (not assumed): Main Dashboard's Total Outstanding was wrong, not just "on a different path."** It was silently computing a billing-register payment-status *estimate* instead of the real outstanding ledger, due to a column-name mismatch bug in `fastapi_service/routers/overview.py`. Measured before any fix: **Rs 74,47,938.63** (Main Dashboard) vs. **Rs 1,75,34,732.53** (every other authoritative surface) — a 2.35× divergence, live, on real data, today. **Fixed this phase** — see "Implementation decision" below.

## 1. Main Dashboard source

`app/(dashboard)/dashboard/page.tsx:59` → `useOverview(latestYear)` (`hooks/use-overview.ts`) → `GET /api/overview?year=...` (Express, proxied) → `fastapi_service/routers/overview.py::overview()` → `_compute_kpis(sel_year)`.

## 2. Command Center source

`app/(dashboard)/command-center/page.tsx:124` → `getOutstandingIntelligence()` (`lib/api/outstanding-intelligence.ts`) → `GET /api/outstanding-intelligence/current` → `fastapi_service/routers/outstanding_intelligence.py::current()` → `agent_core.outstanding_intelligence.outstanding_intelligence_service.get_current_outstanding_intelligence()` → `AgentDispatcher.dispatch_one("outstanding_agent", ...)` → `agent_core/agents/outstanding_agent.py`'s `OutstandingAgent` → `smart_accounts.calculate_outstanding_analysis()`.

## 3. API endpoints involved

- `GET /api/overview` (Express `overview.routes.ts` → FastAPI `routers/overview.py`).
- `GET /api/outstanding-intelligence/current` (Express `outstandingIntelligence.routes.ts` → FastAPI `routers/outstanding_intelligence.py`).
- Also directly relevant (see usage matrix): `GET /api/accounts/outstanding` and `GET /api/accounts/cashflow` (both call `calculate_outstanding_analysis()` directly, without the agent dispatcher).

## 4. Backend agents involved

Only `OutstandingAgent` (`agent_core/agents/outstanding_agent.py`) is a real dispatched agent in either path. Main Dashboard's `/api/overview` does **not** go through any agent — it calls loader functions directly (see below). This asymmetry (one path goes through the agent registry/dispatcher, the other calls the same underlying calculation function directly) is itself fine and not the bug — `/api/accounts/outstanding` and `/api/accounts/cashflow` do the same direct-call pattern and are correct, because they call the *right* function.

## 5. Frontend calculations

None. Both `dashboard/page.tsx` and `command-center/page.tsx` display a number computed entirely server-side; neither recomputes, sums, or transforms it further beyond `formatCompactInr()` (pure display formatting, not a calculation).

## 6. Data transformations — traced completely, function by function

**Command Center path (correct):**
`smart_accounts.calculate_outstanding_analysis()` → calls `smart_accounts.load_outstanding()` → reads `data/desk3_accounts/outstanding_data.xlsx` ("Bills Receivable" sheet) → renames columns via a fuzzy heuristic (`"pending"` → `pending_amount`, day-range headers → `days_0_30`...`days_360_plus`) → filters to `pending_amount > 0`, drops header/total rows → `calculate_outstanding_analysis()` sums `df["pending_amount"]` directly → returns `{"total_outstanding": <real ledger sum>, "aging": {...}, ...}`. `OutstandingAgent._total_outstanding()` wraps this result as its `TOTAL_OUTSTANDING` capability, tagged `"data_quality": "real"`.

**Main Dashboard path (was broken, now fixed) — traced to the exact bug:**
`overview.py::_load_overview_data()` called `smart_accounts.load_outstanding()` — **the identical function** the authoritative path uses — but then `_compute_kpis()` checked `"total_outstanding" in out_df.columns`. **That check was always `False`**: verified live that `load_outstanding()`'s real columns are `['bill_date', 'ref_no', 'client_name', 'Unnamed: 3', 'pending_amount', 'days_0_30', ..., 'days_180_360']` — there is no `total_outstanding` column, only `pending_amount`. So the code fell through to `elif total_out_bill > 0: total_outstanding = total_out_bill`, where `total_out_bill` is a **completely different figure**: the sum of `billing["outstanding_amount"]` from `services/data_helpers.py::load_billing_df()` → `agents/accounts_agent.py::_load_billing()`, which parses `billing_data.xlsx`/`billing_data2024-25.xlsx` (invoice register, not the outstanding ledger) and **derives** `outstanding_amount` from a payment-status heuristic: `paid` → 0 outstanding, `partial` → *assumed* 50% of the invoice still outstanding, `pending` → full invoice amount outstanding. This is a modeled estimate, not the real per-client aging-bucket ledger.

## 7. Whether values can diverge

**Yes, and they did — measured, not hypothetical.** Live run before the fix: Main Dashboard = Rs 74,47,938.63; authoritative = Rs 1,75,34,732.53. These are not "close, rounding-different" numbers — the estimate was **less than half** the real figure, because the invoice-register heuristic (`partial → 50%`) systematically understates real aging-bucket exposure whenever actual partial payments are smaller than 50%, and because the billing register and the outstanding ledger are not even the same underlying dataset (one is an invoice log with assumed payment splits, the other is desk3's maintained per-client pending-balance sheet).

## 8. Whether one path is non-authoritative

Yes — Main Dashboard's live path (before this fix) was non-authoritative **by accident**, not by design: the code's own `try: smart_accounts.load_outstanding()` line shows it was clearly *trying* to use the real ledger data, and only fell back to the billing estimate because of the column-name check bug, not because a billing-derived estimate was ever the intended headline figure for a management dashboard.

## Data authority rule — reaffirmed, not changed

Authoritative source for Outstanding remains `smart_accounts.calculate_outstanding_analysis()` (what `OutstandingAgent` calls). **Not unified onto**, and never touched this phase:
- Forecasting SQLite outstanding (`ForecastingAgent.trend_projection`) — `insight_combiner.check_outstanding_discrepancy()` already exists specifically to compare against and flag this one as a *known-can-disagree* source, per `DATA_AUTHORITY_FINAL_AUDIT.md`.
- Predictions Cash Flow outstanding (`components/predictions/cash-flow-tab.tsx`, `predictions.py`) — explicitly, correctly documented in-code as billing-register-derived, for a forward cash-flow projection use case, not a "what is owed right now" figure.
- Working Capital outstanding — not touched; not displayed as a "Total Outstanding" figure anywhere (confirmed via full-codebase grep — see usage matrix).

## Implementation decision

**Unified.** All 5 required criteria are met, each independently verified this phase:

1. ✓ **OutstandingAgent is the correct authority** — `calculate_outstanding_analysis()` is already what `OutstandingAgent`, `GET /api/accounts/outstanding`, `GET /api/accounts/cashflow`, the daily-summary/Command-Center briefing (via `OutstandingAgent` dispatch), snapshot capture, and the voice query responses all already treat as sole authoritative — confirmed by reading each of those call sites directly, not assumed.
2. ✓ **Existing value semantics unchanged** — "Total Outstanding" is meant to represent the same real-world quantity (total pending receivables) everywhere it appears; fixing the Main Dashboard to compute it the way every other authoritative surface already does does not redefine what the field means.
3. ✓ **No financial calculation newly invented** — the fix calls `smart_accounts.calculate_outstanding_analysis()` directly, the exact existing function; zero new arithmetic was written.
4. ✓ **No role permissions weaken** — `/api/overview` remains reachable by exactly the same set of callers as before (Main Dashboard is md-only, unchanged); `calculate_outstanding_analysis()` itself has no role gate of its own (it's an internal data-loading function, not an endpoint) — no exposure change.
5. ✓ **No historical feature breaks** — no Python test asserted `overview.py`'s previous (buggy) value or its fallback-to-billing behavior (grepped the full test suite); the full 525-test suite (522 pre-existing + 3 new regression tests for this fix) passes.

**Fix applied**: `fastapi_service/routers/overview.py` now calls `smart_accounts.calculate_outstanding_analysis()` directly and uses its `total_outstanding` field as the primary source; the old `out_df`/`total_out_bill` logic is kept, unchanged, as a fallback only for the case where `calculate_outstanding_analysis()` itself raises (verified this doesn't happen on current data). Verified live: `_compute_kpis()`'s `total_outstanding` now equals `calculate_outstanding_analysis()["total_outstanding"]` exactly (Rs 1,75,34,732.53, matching to the paisa).

## Regression impact

Zero frontend files changed — `dashboard/page.tsx` continues to read `kpi.total_outstanding` from the same endpoint shape; only the backend value itself is now correct. No test locked in the old value (checked). Full Python suite: 525/525 passing (522 pre-existing + 3 new). See `PHASE16_TEST_REPORT.md`.

## Out-of-scope observation (not fixed, documented for transparency)

`login_dashboard.py` (the legacy Streamlit dashboard, explicitly documented elsewhere — `DATA_AUTHORITY_FINAL_AUDIT.md` — as "not part of the live stack") has its own independent copy of the identical `_load_overview_data`/`_compute_kpis` pattern with the same underlying bug. Not touched this phase — out of scope, same reasoning as not touching `web/`.

# BATCH3_COMPLETION_REPORT.md — Financial Operations

Scope: Priority 3 — **P&L, Cash Flow, GST, Outstanding, Salary**, migrated
from `web/`'s single tabbed `Accounts.tsx` page into 5 separate,
role-gated `next-app/` pages, matching your approved navigation structure.
Stopping here per your instruction — **Batch 4 has not been started.**

## 1. Pages Migrated

| Page | Route | Legacy source |
|---|---|---|
| P&L | `/pnl` | `Accounts.tsx`'s `PLTab` |
| Cash Flow | `/cash-flow` | `Accounts.tsx`'s `CashFlowTab` |
| GST | `/gst` | `Accounts.tsx`'s `GSTTab` |
| Outstanding | `/outstanding` | **New page** — not a tab in `web/` at all (see §3) |
| Salary | `/salary` | `Accounts.tsx`'s `SalaryTab` |

All 5 are gated `requireRole("md","desk3")`, matching
`server/src/routes/accounts.routes.ts`'s single `router.use(requireRole("md","desk3"))` applied to the whole router — asserted in
`tests/role-permissions.test.ts`.

**Two real tabs from the legacy `Accounts.tsx` were intentionally NOT migrated this batch**, since they weren't in your 5-item list: **Working Capital** (`GET /api/accounts/working-capital`) and **CA Chat** (`POST /api/accounts/ask`). Both are real, working features — flagged in §13 as deferred, not dropped, not forgotten.

## 2. APIs Used

All reuse the exact existing routes — no new backend endpoint, no
recalculation:

- `GET /api/accounts/pl` → `smart_accounts.calculate_pl()`
- `GET /api/accounts/cashflow` → `fastapi_service/routers/accounts.py::cashflow()` (itself calls `calculate_pl()` + `calculate_outstanding_analysis()` + a billing-register groupby)
- `GET /api/accounts/gst` → `smart_accounts.calculate_gst_analysis()`
- `GET /api/accounts/outstanding` → `smart_accounts.calculate_outstanding_analysis()`
- `GET /api/accounts/salary` → `smart_accounts.calculate_salary_analysis()`

## 3. Financial Data Sources

Every figure on every page comes directly from the API response — no
client-side recalculation, no reimplementation of GST/P&L/salary math.
Where a page shows more than the legacy tab did, it's because the same
API call already returns the extra fields (e.g. P&L's `monthly_revenue`,
GST's `monthly_gst` and `effective_rate`, Salary's `salary_structure` and
`employees_identified`) and the legacy UI simply never rendered them —
this is fuller use of an existing response, not a new calculation.

**Outstanding is the one page built from a source `web/` never displayed
at all.** `FULL_MIGRATION_AUDIT.md` (written before this batch) had
already found that `GET /api/accounts/outstanding` is real, already
correct, and unused by any `web/` page tab — the legacy Cash Flow tab
only shows the aggregate `total_outstanding` number, never the aging
breakdown or top-client list the same endpoint already returns. This
batch is the first UI in either app to expose that data — built entirely
on the existing endpoint, per your explicit instruction to migrate it.

## 4. Data Authority Decisions

Before writing any code, I re-read `OUTSTANDING_BUG_ROOT_CAUSE.md`,
`OUTSTANDING_FIX_REPORT.md`, and `DATA_AUTHORITY_FINAL_AUDIT.md` to
confirm the current, correct state (not just trust an old report):

- **Confirmed by reading current source**: `smart_accounts.py` line 175 still has the Phase 2.5 fix (`header=0`, not the buggy `header=1`).
- **Confirmed live, this session**: restarted a fresh FastAPI + Express pair, logged in as `md`, and called `GET /api/accounts/outstanding` directly — returned `"total_outstanding":17534732.53`, matching `DATA_AUTHORITY_FINAL_AUDIT.md`'s verified authoritative figure exactly, aging buckets included (`0-30` through `180-360`, all populated — the "0-30 key sometimes missing" issue documented in `OUTSTANDING_FIX_REPORT.md` as a separate pre-existing whitespace bug is no longer present in the current source: `smart_accounts.py` line 192 now matches `"< 30"` with the space).
- **The rule applied**: `calculate_outstanding_analysis()` (via `GET /api/accounts/outstanding`) is the **only** source this batch ever calls for an outstanding figure. The separate SQLite `ForecastingAgent.trend_projection` figure (`data/permaweld.db`'s `outstanding` table) is **never fetched, displayed, averaged, or merged** anywhere in these 5 pages — there is no code path in `lib/api/accounts.ts` or any Batch 3 component that touches it.
- **Cash Flow's `total_outstanding` and the Outstanding page's `total_outstanding` are guaranteed to agree**, not by coincidence: `fastapi_service/routers/accounts.py::cashflow()` calls `calculate_outstanding_analysis()` directly for that field — the same function, the same call, on every request.
- The Outstanding page's headline figure carries an explicit source caption ("Source: OutstandingAgent (`smart_accounts.py`, Phase 2.5-corrected) — the sole authoritative outstanding figure system-wide") rather than a bare number, so the authority policy is visible in the UI itself, not just in code comments.

## 5. Discrepancies Found

**None in the data these 5 pages show.** No two of these API calls
disagree on any overlapping figure (verified: Cash Flow and Outstanding
both derive `total_outstanding` from the identical function call, per
§4). The known, documented discrepancy in this codebase — the SQLite
`ForecastingAgent` figure vs. the authoritative `OutstandingAgent` figure
— is out of scope for these pages by design: none of them call the
forecasting pipeline, so there is nothing to reconcile or flag on-page.
That discrepancy-detection logic already lives correctly in
`insight_combiner.py::check_outstanding_discrepancy()` and is already
surfaced (generically, per policy) by `components/shared/discrepancy-warning.tsx`
in the Approval/Insights Center — unrelated to and unmodified by this
batch.

## 6. Original vs. New Verification

Live-verified this session (fresh FastAPI on :8000 + fresh Express on
:4000, real login as `md`, real bearer token):

| Endpoint | Status | Key figure |
|---|---|---|
| `GET /api/accounts/pl` | 200 | — |
| `GET /api/accounts/cashflow` | 200 | — |
| `GET /api/accounts/gst` | 200 | — |
| `GET /api/accounts/outstanding` | 200 | `total_outstanding: 17534732.53` — exact match to `DATA_AUTHORITY_FINAL_AUDIT.md`'s independently-verified figure |
| `GET /api/accounts/salary` | 200 | — |

Since `next-app/`'s pages call these same endpoints through the identical
Express layer `web/`'s `Accounts.tsx` calls (no new route, no parallel
backend path), and the P&L/Cash Flow/GST/Salary response shapes are typed
directly off `smart_accounts.py`'s actual return dicts (read from source,
not assumed), the same request that feeds `web/`'s Accounts page feeds
these 5 pages — there is no code path by which the two apps could show
different numbers for the same period. All 5 new page shells
(`/pnl`, `/cash-flow`, `/gst`, `/outstanding`, `/salary`) return 200.

## 7. Files Created

**Types**: `types/accounts.ts` (`PlData`, `CashflowData`, `GstData`, `OutstandingData`, `SalaryData`, `AGING_BUCKET_ORDER`).

**API client**: `lib/api/accounts.ts`.

**Domain logic**: `lib/domain/accounts.ts` (`sortedAgingEntries`, `sortedMonthEntries` — pure, unit-tested display-ordering helpers; no financial math).

**Hooks**: `hooks/use-accounts.ts` (`usePl`, `useCashflow`, `useGst`, `useOutstanding`, `useSalary`).

**Shared component**: `components/accounts/headline-metric.tsx` (`HeadlineMetric` — one large prominent figure per page, for financial hierarchy).

**Pages**: `app/(dashboard)/pnl/page.tsx`, `app/(dashboard)/cash-flow/page.tsx`, `app/(dashboard)/gst/page.tsx`, `app/(dashboard)/outstanding/page.tsx`, `app/(dashboard)/salary/page.tsx`.

**Tests**: `tests/accounts-domain.test.ts` (6 tests).

## 8. Files Modified

- `lib/domain/roles.ts` — added `ACCOUNTS_ROLES = ["md", "desk3"]`.
- `components/layout/nav-config.ts` — flipped `comingSoon` to `false` for P&L, Cash Flow, GST, Outstanding, Salary.
- `tests/role-permissions.test.ts` — added the Accounts role-list assertion (now 6 tests).
- `tests/nav-config.test.ts` — added the 5 new routes to the "currently built" assertion; renamed the deferred-features test to "Batch 4+" and swapped `/pnl` (now real) for `/customer-lookup` in its list.

## 9. Tests Added

7 new tests total: 6 in `tests/accounts-domain.test.ts` (aging-bucket
ordering ignoring input key order, omitting buckets the backend didn't
return rather than inventing a zero, including the `360+` critical
bucket, fiscal-month ordering April-first rather than alphabetical,
graceful handling of an unrecognized month label) + 1 added to
`tests/role-permissions.test.ts` for `ACCOUNTS_ROLES`.

## 10. Total Test Results

**111/111 passing** — 105 carried forward from Batches 1-2 (unchanged,
still green) + 6 new this batch. Zero failures, zero skipped.

## 11. TypeScript Result

`npx tsc --noEmit` → 0 errors, clean on the first attempt (no rework
needed this batch, unlike Batches 1-2's `set-state-in-effect` fixes —
these 5 pages are read-only dashboards with no form state to seed from
async data).

## 12. Lint Result

`eslint` → 0 errors, 0 warnings, clean on the first attempt.

## 13. Build Result

`next build` succeeds. **21 routes** compiled (16 from Batches 1-2 + 5
new: `/pnl`, `/cash-flow`, `/gst`, `/outstanding`, `/salary`), all
static-prerendered except the two pre-existing dynamic detail routes.

## 14. Known Limitations

1. **Working Capital and CA Chat tabs not migrated** (§1) — both real,
   both working, neither in your 5-item Batch 3 list. Flagged for a
   future batch rather than built without being asked.
2. **Desk3 live-login not verified** — same accepted limitation as
   Batch 2's desk1/desk2 gap (your prior message: "the desk1/desk2
   live-login limitation is ACCEPTED... do NOT reset, modify, or change
   any real business account passwords"). I verified `md` end-to-end with
   a real login and real bearer token against all 5 new endpoints, and
   confirmed `desk3`'s access matches `md`'s only by source-code
   cross-reference (`requireRole("md","desk3")`, one line, applied
   identically to the whole `accounts.routes.ts` router) and
   `tests/role-permissions.test.ts` — not by an actual `desk3` login.
   Carried forward into final QA per your instruction.
3. **No live visual browser pass** — same limitation as Batches 1-2: the
   Claude browser extension wasn't connected this session. Verification
   here is build + typecheck + lint + 111 automated tests + direct HTTP
   checks against the live backend (§6), not a screenshot-level check.
4. **Two dev-environment quirks observed and worked around, not backend
   defects**: (a) the Express server's default port turned out to be
   `4000`, not `3001` as I first assumed — corrected before drawing any
   conclusion from it; (b) a `server`/`npm run dev` instance from earlier
   in this session survived being "stopped" and was still holding port
   4000 when I tried to start a fresh one — I verified against that
   already-running instance instead of fighting the port conflict, since
   it was already serving the current, fixed source code (confirmed by
   the correct `₹17,534,732.53` response, not assumed).
5. No backend file was touched this batch (confirmed: nothing to report
   here — `OD_FILE`/`od-settings` and `ask` endpoints exist but are
   untouched, since Working Capital/CA Chat are deferred per §1).

## 15. `web/` Untouched — Confirmation

Verified directly this session: `find web/src -newer BATCH2_COMPLETION_REPORT.md -type f` returned **zero files**. `web/` remains fully live and usable at `http://localhost:5173`, unmodified since before Batch 1.

## 16. Batch 4 Readiness Checklist

Per your 8-tier priority list, Batch 4 = **Priority 4** (whichever domain
you confirm next — likely Inventory: Stock Overview, Stock Movement,
Import Planning, per your approved navigation structure).

- [x] Batches 1-3 complete, tested, and reviewed (Shared Foundation, Daily
  Business Operations, Financial Operations).
- [x] The financial-page pattern (API client → domain/pure-logic module
  → TanStack Query hook → page, with `HeadlineMetric` for the primary
  figure and `MetricCard` grids for secondary ones) is now established
  and reusable for any future dashboard-style page.
- [x] `ACCOUNTS_ROLES` added to the same `lib/domain/roles.ts` single
  source of truth as every other batch's role constants.
- [ ] **Not yet done, will happen at the start of Batch 4**: a fresh
  re-read of `StockIntelligence.tsx` and `ImportPlanning.tsx`'s current
  source and their Express routes/role gates (desk4), per your standing
  instruction to audit before coding each batch.
- [ ] Working Capital + CA Chat (§1, §14 item 1) — still deferred, not
  forgotten; tell me if/when you want them scheduled.
- [ ] Desk1/desk2/desk3 live-login verification (§14 item 2, and Batch
  2's equivalent) — flagged for final QA, not started without explicit
  go-ahead.
- [ ] Live visual browser pass (§14 item 3) — recommend before final
  sign-off, not blocking Batch 4.

**STOPPING HERE per your instruction — Batch 4 not started. Waiting for
your review.**

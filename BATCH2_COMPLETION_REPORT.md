# BATCH2_COMPLETION_REPORT.md — Daily Business Operations

Scope: Priority 2 — **Data Entry, Tender, Sales, Quotations, Invoices**,
migrated from `web/` into `next-app/` on top of Batch 1's shared
foundation. Tender received the priority emphasis you specified (Desk2's
primary domain). Stopping here per your instruction — **Batch 3 has not
been started.**

## 1. Pages Migrated

| Page | Route | Backend role gate | Frontend allow-list |
|---|---|---|---|
| Data Entry | `/data-entry` | `requireAuth` only (no `requireRole`) | `md, desk1, desk2, desk3, desk4` |
| Tender | `/tender` | `requireRole("md","desk2")` | `md, desk2` |
| Sales | `/sales` | `requireRole("md","desk1")` | `md, desk1` |
| Quotations | `/quotations` | `requireRole("md","desk1","desk2")` | `md, desk1, desk2` |
| Invoices | `/invoices` | `requireRole("md","desk1")` | `md, desk1` |

Every allow-list is asserted against the actual Express route source in
`tests/role-permissions.test.ts` (§13), not just eyeballed.

## 2. Original Functionality Comparison

**Data Entry** (`web/src/pages/DataEntry.tsx`, 927 lines) — all 8 sub-forms
migrated with identical fields and role-tab logic: Sales Entry, Billing
Entry, Tender Entry, Stock In, Stock Dispatch, Tender Submission Log,
Outstanding Update, and the "View Entries" table tab. The per-role tab set
(`tabsForRole`) is a pure, unit-tested port of the legacy switch — desk1
sees Sales only, desk2 sees Tender + Submission, desk3 sees Billing +
Outstanding, desk4 sees Stock In + Dispatch, md sees all 8. Nothing
simplified or dropped; every field, every debounced duplicate check
(sales/billing/tender), and the collapsible stock summary in Stock In are
all present.

**Tender** (`web/src/pages/Tender.tsx`, 749 lines) — all 5 tabs migrated:
Overview (KPI cards + PO-status pie + top-clients bar chart), Data
(search+table, capped at first 8 columns exactly like the legacy
`.slice(0, 8)`), New Tender (the quotation-style per-offer tracker with
Product/Service branching, live stock-price lookup, Save/Delete), Saved
Tenders (search+table+3 KPIs), and Awarded (nested List/Add sub-tabs,
pre-filling from a selected saved offer). Nothing simplified — the
Product-vs-Service conditional detail sections, GST subtotal math, and
delete-with-confirm flow are all intact.

**Sales** (`web/src/pages/Sales.tsx`, 143 lines) — full year selector + 4
charts (Monthly trend, Top Clients, Product Mix, Quarterly), same KPI
cards, same data shapes.

**Quotations** (`web/src/pages/Quotation.tsx`, 414 lines) — New Quotation
(Product/Service branching, per-item HSN auto-fill from the same
`HSN_CODES_MAP`, P&F 2% surcharge checkbox, GST breakdown, PDF
generate+download) and Past Quotations (search, per-desk ownership filter,
Edit/Download/Delete). Nothing invented — the "category is a free dropdown
per desk, not forced" behavior from the legacy code's own comment is
preserved verbatim.

**Invoices** (`web/src/pages/Invoices.tsx`, 359 lines) — New Invoice
(PO-linking from Awarded tenders, per-row product catalog price/stock
auto-fill, low-stock warning, GST-applicable toggle with rate selector),
All Invoices (list + 3 KPIs), and Print (HTML preview/download — same
client-rendered invoice template the legacy page builds, not a new PDF
pipeline).

## 3. Files Created

**API clients** (`lib/api/`): `stock.ts`, `tender.ts`, `sales.ts`,
`quotation.ts`, `invoices.ts`.

**Domain logic** (`lib/domain/` — new directory this batch, pure
functions kept separate from components so business math is unit-testable
without rendering): `roles.ts`, `data-entry-tabs.ts`, `tender.ts`,
`quotation.ts`, `invoices.ts`.

**Utilities**: `lib/utils/download.ts`.

**Types**: `types/tender.ts`, `types/sales.ts`, `types/quotation.ts`,
`types/invoices.ts`.

**Hooks**: `hooks/use-stock.ts`, `hooks/use-data-entry.ts`,
`hooks/use-tender.ts`, `hooks/use-sales.ts`, `hooks/use-quotation.ts`,
`hooks/use-invoices.ts`.

**Shared component**: `components/shared/form-field.tsx` (`Field`,
`FormStatus`, `nativeSelectClass` — used by all 5 pages' forms instead of
each re-declaring the same label/status/select markup).

**Feature components**:
- `components/data-entry/`: `sales-entry-form.tsx`, `billing-entry-form.tsx`, `tender-entry-form.tsx`, `stock-in-form.tsx`, `stock-dispatch-form.tsx`, `tender-submission-form.tsx`, `outstanding-update-form.tsx`, `view-entries-tab.tsx`
- `components/tender/`: `tender-overview-tab.tsx`, `tender-data-tab.tsx`, `new-tender-tab.tsx`, `saved-tenders-tab.tsx`, `awarded-tab.tsx`
- `components/sales/`: `sales-charts.tsx`
- `components/quotation/`: `new-quotation-tab.tsx`, `past-quotations-tab.tsx`
- `components/invoices/`: `new-invoice-tab.tsx`, `invoice-list-tab.tsx`, `print-invoice-tab.tsx`

**Pages**: `app/(dashboard)/data-entry/page.tsx`,
`app/(dashboard)/tender/page.tsx`, `app/(dashboard)/sales/page.tsx`,
`app/(dashboard)/quotations/page.tsx`, `app/(dashboard)/invoices/page.tsx`.

**Tests** (new files): `tests/role-permissions.test.ts`,
`tests/data-entry-tabs.test.ts`, `tests/tender-calculations.test.ts`,
`tests/quotation-calculations.test.ts`, `tests/invoice-stock-warning.test.ts`,
`tests/role-home.test.ts`.

## 4. Files Modified

- `lib/api/client.ts` — added `apiDelete`, `apiPostBlob`, `apiGetBlob` (binary PDF round-trip for Quotation generate/download).
- `lib/api/data-entry.ts` — added `getEntries`, `postSalesEntry`, `postBillingEntry`, `postTenderEntry`, `postStockIn`, `postStockDispatch`, `getTenderSubmissions`, `postTenderSubmission`, `getOutstandingSummary`, `getClientListForOutstanding`, `postOutstandingUpdate`.
- `types/data-entry.ts` — added the 6 form-state interfaces, `DuplicateCheckResult`, `EntriesData`, `SubmissionRow`, `TenderSubmissionsView`, `OutstandingPendingClient`.
- `hooks/use-duplicate-check.ts` — import path fix only (`DuplicateCheckResult` moved to `types/data-entry.ts`); no behavior change, still passes its 3 Batch 1 tests unchanged.
- `components/layout/nav-config.ts` — flipped `comingSoon` to `false` for Data Entry, Sales, Quotations, Invoices, Tender (the 5 real pages built this batch).
- `stores/auth-store.ts` — `ROLE_HOME` updated: desk1→`/sales`, desk2→`/tender`, desk3/desk4→`/data-entry` (previously all 4 pointed to `/unavailable`, from when only `md` had working content).
- `types/auth.ts` — corrected `MD_ONLY`'s comment, which claimed "every role but md is unsupported" — no longer true as of this batch.
- `app/unavailable/page.tsx` — copy corrected: it no longer claims "every page in this app is md-only," since desk1-4 now have real pages; the screen now honestly means "not *this* page," not "nothing works for your role."
- `app/(dashboard)/quotations/page.tsx` — added `key={editQuote?.quote_no ?? "new"}` on `NewQuotationTab` (see §9, lint fix).
- `tests/nav-config.test.ts` — updated the "currently built" assertion to include the 5 new routes, added a test confirming Batch 3+ features are still honestly `comingSoon`.

## 5. APIs Connected

All reuse the exact existing Express routes (which themselves proxy to the
same FastAPI/Python business logic) — no new backend route, no duplicated
calculation beyond what `web/`'s own frontend already did (GST math, HSN
lookup, tender/quotation subtotal math):

- `server/src/routes/dataEntry.routes.ts` — `/meta`, `/entries`, `/check-duplicate/{sales,billing,tender}`, `/sales`, `/billing`, `/tender`, `/stock-in`, `/stock-dispatch`, `/tender-submission(s)`, `/outstanding-summary`, `/outstanding-update`, `/client-list-for-outstanding`
- `server/src/routes/tender.routes.ts` — `/years`, `/overview`, `/data`, `/meta`, `/saved` (GET/POST/DELETE), `/awarded` (GET/POST)
- `server/src/routes/sales.routes.ts` — `/years`, `/overview`
- `server/src/routes/quotation.routes.ts` — `/next-number`, `/history`, `/generate` (binary PDF), `/download/:quoteNo` (binary PDF), `/:quoteNo` (DELETE)
- `server/src/routes/invoices.routes.ts` — `/next-number`, `/awarded`, `` (GET/POST)
- `server/src/routes/stock.routes.ts` — `/summary`, `/products`, `/products/:name` (read-only lookups shared by Tender/Quotation/Invoices/Data Entry's Stock In)

**Live end-to-end verification** (logged in as `md`, real bearer token,
against the running Express/FastAPI pair): `GET /api/data-entry/meta` → 200,
`GET /api/tender/overview` → 200, `GET /api/sales/years` → 200,
`GET /api/quotation/next-number` → 200, `GET /api/invoices/next-number` →
200. All 5 new page shells (`/data-entry`, `/tender`, `/sales`,
`/quotations`, `/invoices`) return 200.

## 6. Role Permissions Verified

- Backend remains fully authoritative — no route's `requireRole(...)` call
  was touched. `lib/domain/roles.ts` centralizes the frontend allow-lists
  and `tests/role-permissions.test.ts` asserts each one matches the
  backend exactly (5 tests, one per page).
- `ROLE_HOME` (§4) now sends every role to a page it's actually allowed on
  — verified in `tests/role-home.test.ts` (5 tests), including an explicit
  assertion that no role is routed to `/unavailable` on login.
- Data Entry intentionally has the widest allow-list (all 5 roles) because
  its backend route has no `requireRole` beyond `requireAuth` — matching
  `login_dashboard.py`'s original "every desk gets its own entry forms"
  design, not a gap.
- `/unavailable`'s copy was corrected (§4) since it previously made a
  now-false claim that would have actively misled a desk1-4 user landing
  there from an unrelated page (e.g. desk1 clicking into `/automation`,
  which remains `md`-only and untouched this batch).

## 7. Forms Migrated

8 in Data Entry (Sales Entry, Billing Entry, Tender Entry, Stock In, Stock
Dispatch, Tender Submission, Outstanding Update, plus the read-only View
Entries tab), 2 in Tender (New Tender, Add Awarded), 2 in Quotation (New
Quotation, its Edit-prefill path), 1 in Invoices (New Invoice) — 13 real,
submitting forms total, every one wired to its real POST/PUT endpoint with
real validation (required-field checks matching the legacy page's own
`if (!x) return setStatus(...)` guards) and real loading/error states via
`useMutation`.

## 8. Tables Migrated

Every table reuses Batch 1's shared `DataTable` rather than a bespoke
implementation per page (the one exception spelled out in the "no
duplication" rule): Data Entry's View Entries (4 sub-tables), Tender's
Data tab and Saved Tenders and Awarded List, and the submissions table in
Data Entry's Tender Submission form. Two tables (Saved Tenders, Awarded
List) pre-format their rows into human-readable column names (`"Offer
No"`, `"Value"` as formatted currency) before handing them to `DataTable`,
rather than forking the table component itself.

## 9. Bugs Found

One class of bug, found and fixed across **7 locations** during
implementation (not present in the shipped code — caught by `npm run
lint` before commit, same `react-hooks/set-state-in-effect` rule Batch 1
hit once): every place a legacy `useEffect` synchronously called
`setState` to seed local form state from async query data or to react to a
prop/selection change. Fixed with three different idiomatic patterns
depending on the case:
1. **Never-user-edited display values** (Quotation No, Invoice No) — removed
   the local state entirely; now derived directly from the query
   (`nextNumber.data?.quote_no ?? ""`).
2. **"Default until the user overrides it" values** (Sales' selected year,
   Print Invoice's selected invoice, Quotation's Terms textarea) —
   replaced with a nullable `xOverride` state that falls back to the
   fetched default when `null`, so there's no effect at all.
3. **User-driven re-derivation** (Tender's "Select or New" dropdown,
   Awarded's offer-no picker, Quotation's Edit-prefill) — moved the
   state-setting into the `onChange`/selection handler itself (a real user
   event, not an effect), or — for the Quotation Edit case, where several
   pieces of state must be seeded together from a prop — keyed the
   component (`key={editQuote?.quote_no ?? "new"}`) so React remounts it
   with fresh `useState` lazy initializers instead of an effect writing
   over live state.

No other bugs were found. `npx tsc --noEmit` and `npm run lint` both
passed clean on the first attempt for every file's core logic; only the
effect-timing issue above required rework.

## 10. Bugs Fixed

Same 7 locations as §9 — all fixed and re-verified: `npx tsc --noEmit` →
0 errors, `npm run lint` → 0 errors, 0 warnings, and the full test suite
(§13) still 105/105 passing after the rework.

## 11. Tests Added

36 new tests across 6 new files, plus 1 new test in the existing
`tests/nav-config.test.ts` (7 → 8 tests in that file):

| File | Tests | Covers |
|---|---|---|
| `role-permissions.test.ts` | 5 | Each page's frontend allow-list matches its backend `requireRole(...)` exactly |
| `data-entry-tabs.test.ts` | 8 | `tabsForRole` per-role tab sets + `viewEntriesShowFor` scoping |
| `tender-calculations.test.ts` | 5 | Tender subtotal/GST math (Product vs Service, Karnataka vs IGST) |
| `quotation-calculations.test.ts` | 7 | Quotation subtotal/P&F math + HSN auto-fill lookup |
| `invoice-stock-warning.test.ts` | 5 | Low-stock warning boundary conditions |
| `role-home.test.ts` | 5 | `ROLE_HOME` sends every role to a page it's actually allowed on |
| `nav-config.test.ts` (+1) | — | Confirms Batch 3+ features are still honestly `comingSoon` |

Business-logic math (GST, P&F, low-stock, tab routing) was deliberately
extracted into pure functions under `lib/domain/` specifically so it could
be tested without rendering — the same reasoning Batch 1 applied to
`GstBreakdown`.

## 12. Total Test Results

**105/105 passing** — 69 carried forward from Batch 1 (unchanged, still
green) + 36 new this batch. Zero failures, zero skipped. (`npm run test`
→ 18 test files, 105 tests, ~16s.)

## 13. Build Result

`next build` succeeds. **16 routes** compiled (11 from Phase 8/Batch 1 +
5 new: `/data-entry`, `/tender`, `/sales`, `/quotations`, `/invoices`),
all static-prerendered (`○`) except the two pre-existing dynamic detail
routes. TypeScript strict mode clean (`npx tsc --noEmit` → 0 errors).

## 14. Lint Result

`eslint` → 0 errors, 0 warnings, after fixing the 7 `set-state-in-effect`
instances documented in §9/§10.

## 15. Known Limitations or Issues

1. **Desk1/desk2 role access verified against source, not live browser
   login.** I confirmed `md` end-to-end with a real login and real bearer
   token against every new API group (§5), and confirmed the frontend/
   backend role lists match exactly via source-code cross-reference and
   `tests/role-permissions.test.ts`. I did **not** log in as `desk1` or
   `desk2` live, because doing so would require resetting their real
   passwords (`users.json` shows both as bcrypt-hashed with
   `needsReset: false` — I don't know their plaintext passwords), and
   resetting a business account's password without being asked is outside
   what I'll do on my own initiative. If you want this fully live-verified
   for desk1-4, tell me and I'll reset a test account's password the same
   way I did for Demo Person 02 earlier this session.
2. **No live visual browser pass** — same limitation as Batch 1: the
   Claude browser extension wasn't connected this session. Verification
   here is build + typecheck + lint + 105 automated tests + direct HTTP
   checks against the live backend (§5), not a screenshot-level visual
   check. Recommend a manual click-through before treating this as fully
   signed off.
3. **Quotation's `subtotal <= 0` guard on the Service branch** doesn't
   distinguish "quantity or rate not yet entered" from "intentionally
   zero" — this is inherited exactly from the legacy page's own check, not
   a new gap.
4. **Print Invoice's HTML-based preview/download** (not a real PDF) is
   preserved exactly as the legacy page built it — it is a different,
   simpler mechanism than Quotation's backend-generated PDF, and I did not
   "upgrade" it to match, since that would be inventing new functionality
   beyond what `web/` has today.
5. No backend file was touched this batch (confirmed: nothing to report
   here).

## 16. `web/` Untouched — Confirmation

Verified directly this session: `find web -newer BATCH1_COMPLETION_REPORT.md -type f` (excluding `node_modules`) returned **zero files**. `web/` remains fully live and usable at `http://localhost:5173` throughout, unmodified since before Batch 1.

## 17. Batch 3 Readiness Checklist

Per your 8-tier priority list, Batch 3 = **Priority 3** (whichever domain
you confirm next — Accounts P&L/Cash Flow/GST/Outstanding/Salary/Customer
Lookup, per your approved navigation structure).

- [x] Shared foundation (Batch 1) and Daily Business Operations (Batch 2)
  both complete, tested, and reviewed.
- [x] Pattern now proven end-to-end across 5 real pages: API client
  module → domain/pure-logic module (where math exists) → TanStack Query
  hook → feature component → role-gated page, with `lib/domain/roles.ts`
  as the single source of truth for allow-lists.
- [x] The `react-hooks/set-state-in-effect` fix patterns from §9 (derive
  directly, nullable-override state, or key-based remount) are now
  established precedent — Batch 3's forms should hit this rule too (it's
  inherent to porting any "seed local state from async data" legacy
  `useEffect`), and should reuse the same three fixes rather than
  reinventing them.
- [ ] **Not yet done, will happen at the start of Batch 3**: a fresh
  re-read of the actual Accounts pages' current source (`PnL.tsx`,
  `CashFlow.tsx`, `GST.tsx`, `Outstanding.tsx`, `Salary.tsx`,
  `ClientProfile.tsx`) and their Express routes/role gates, per your
  standing instruction to audit before coding each batch.
- [ ] Desk1/desk2 live-login verification (§15 item 1) — flagged for you,
  not started without explicit go-ahead.
- [ ] Live visual browser pass (§15 item 2) — recommend before or shortly
  after Batch 3, not blocking it.

**STOPPING HERE per your instruction — Batch 3 not started. Waiting for
your review.**

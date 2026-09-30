# BATCH4_COMPLETION_REPORT.md — Inventory & Tally

Scope: Priority 4 — **Stock Overview, Stock Movement, Import Planning,
Live Tally, Tally Sync**, plus one additional real feature found during
the required audit re-read (**Tally Connect**). Stopping here per your
instruction — **Batch 5 has not been started.**

## 1. Pages/Features Migrated

| Page | Route | Legacy source | Backend role gate |
|---|---|---|---|
| Stock Overview | `/stock` | `web/src/pages/StockIntelligence.tsx` | none beyond `requireAuth` (frontend mirrors legacy `RoleRoute`: `md, desk4`) |
| Stock Movement | `/stock-movement` | **New** — real API, no dedicated `web/` page (see §7) | same as above |
| Import Planning | `/import-planning` (5 tabs) | `web/src/pages/ImportPlanning.tsx` | `requireRole("md")` |
| Live Tally | `/tally` (7 tabs) | `web/src/pages/Tally.tsx` | `requireRole("md")` |
| Tally Connect | `/tally-connect` | `web/src/pages/TallyConnect.tsx` — real page the originally-approved nav tree omitted | `requireRole("md")` |
| Sync | `/tally-sync` | `web/src/pages/LiveSync.tsx` | `requireRole("md")` |

Working Capital and CA Chat remain tracked in
`NEXTAPP_MIGRATION_BACKLOG.md` per your instruction — unaffected by this
batch, not in scope here.

## 2. Original vs. New Functionality Comparison

**Stock Overview**: identical 3 headline cards (Total Products, Low
Stock, Out of Stock) and full per-category/sub-category balance
breakdown. `total_value` is deliberately never shown — see §5.

**Import Planning**: all 5 tabs migrated (Import Plan, Capital
Allocation, Sales Velocity, Stock Aging, FX Impact) with every field the
legacy page showed, plus two real, previously-unsurfaced endpoints
(`GET /api/import-planning/ai-import-advice`, `ai-capital-advice`) added
as on-demand "Get AI Advice" buttons in the Plan/Capital tabs — real
Claude calls, never auto-fired, never fabricated text.

**Live Tally**: all 7 tabs migrated (Overview, Sales, Stock, Outstanding,
Purchases, Analytics, AI Chat) with identical metrics, charts, and
empty-state ("No data yet — export X from Tally") behavior. The AI Chat
tab reuses Batch 1's shared `AgentChat` component instead of a bespoke
chat implementation.

**Tally Connect**: identical connection-status cards, host/port config
form, and Fetch Sales/Stock/Outstanding test buttons.

**Sync**: identical Run Sync Now button, today's-summary cards, live
alerts list, and per-file freshness table.

## 3. Inventory Data Sources

Two genuinely separate, previously-conflated data sources exist across
these pages — this was the central finding of this batch's audit:

1. **Live Excel source** (`utils/stock_loader.py`, reads `data/stock/*.xlsx` directly) — backs `/api/stock/summary`, `/api/stock/products`, `/api/stock/products/:name`, and (new this batch) `/api/stock/dispatch-log`. Powers Stock Overview and Stock Movement.
2. **SQLite snapshot** (`data/permaweld.db`'s `stock` table, a periodic bulk import — confirmed this session to be a single timestamp shared by all 120 rows) — backs every `/api/import-planning/*` endpoint. Powers Import Planning only.

These two sources were **never merged or cross-referenced** anywhere in
this batch's code — each page states its own source.

## 4. Data Freshness Information

- **Stock Overview / Stock Movement**: freshness = "as fresh as the last
  Excel export to `data/stock/`" — no live timestamp exists in the source
  data itself, so both pages carry a `SourceBadge kind="REAL"` with that
  caption rather than a false "live" claim.
- **Import Planning**: live-verified this session via direct SQLite query
  — `SELECT MIN(last_updated), MAX(last_updated) FROM stock` returned a
  single value, `2026-05-19 12:32`, for all 120 rows — **~108 days stale**
  as of this batch (2026-09-04), consistent with
  `INVENTORY_AGENT_CAPABILITY_REPORT.md`'s prior finding of "~107 days
  stale." A new backend field, `source_last_updated` (see §9), now flows
  through every Import Planning endpoint's response so the frontend
  computes and displays this staleness dynamically (`lib/domain/import-planning.ts::daysSince`/`classifyStockTableFreshness`)
  rather than a hardcoded date that would silently go wrong the moment
  the table is ever refreshed. Every Import Planning tab shows a
  `FreshnessNotice` with the real source, exact timestamp, and computed
  day-count.

## 5. REAL vs. ESTIMATED vs. HEURISTIC vs. STALE Classifications

A new `SourceBadge` component (`components/ui/badge.tsx`) renders these 4
labels verbatim, per metric:

| Metric | Classification | Why |
|---|---|---|
| Stock Overview totals/categories | **REAL** | Direct read of the live stock workbook, no modeling |
| Stock Movement (dispatch log) | **REAL** | Genuine per-event dispatch/delivery rows, no modeling |
| `total_value` (Stock Overview API field) | **Not rendered** | `get_stock_summary()` hardcodes this to `0` — confirmed by reading `utils/stock_loader.py` line 480. Never shown, to avoid implying "stock is worth ₹0." |
| Import Planning — Sales Velocity's `velocity_score` | **HEURISTIC** | A stock-**value** quartile (`pd.qcut` on the `value` column), not a measure of actual sales/movement speed. Field name preserved verbatim; a prominent on-page notice explains what it actually measures and points to Stock Movement for real movement data — see §7's explicit instruction on this. |
| Import Planning — `monthly_consumption`, `days_remaining` | **ESTIMATED** | Assumes a flat 10% of stock value consumed per month — not derived from real sales history |
| Import Planning — Stock Aging `status`/`priority` | **ESTIMATED** | Fixed value/balance thresholds applied to real balances |
| Import Planning — FX Impact figures | **ESTIMATED** | Assumes a flat 30% of value is USD-linked |
| Import Planning — the whole SQLite `stock` table | **STALE** | ~108 days old, confirmed live this session (§4) |
| Tally tabs (Overview/Sales/Stock/Outstanding/Purchases/Analytics) | **REAL** | Direct reads of the user's own Tally Excel exports — no modeling beyond what the legacy page already displayed |

## 6. Tally APIs/Features Migrated

`GET /api/tally/{overview,sales,stock,outstanding,purchases,analytics,quick-questions}`,
`POST /api/tally/ask`, `GET /api/tally-connect/status`,
`POST /api/tally-connect/config`, `GET /api/tally-connect/fetch/:type`,
`GET /api/live-sync/{status,today-summary}`, `POST /api/live-sync/sync`.
Every one reused exactly as-is — no Tally business logic, sync logic, or
report calculation was duplicated or reimplemented; `next-app/` calls the
identical Express routes `web/` calls.

## 7. Stock Movement Verification

Per your explicit checklist, performed **before** writing any UI:

1. **Verify the API still works** — found `GET /stock/dispatch-log`
   already existed in `fastapi_service/routers/stock.py`, but had **no
   Express pass-through** (confirmed by grep — not present anywhere in
   `server/src/routes/`), so no frontend could ever reach it. Added the
   minimal, disclosed pass-through (§9). Then called it live and found it
   **500'd** on real data — a genuine, previously-undiscovered bug (this
   route had never been called by anything before this batch). Root
   cause and fix in §11/§12.
2. **Verify real data** — after the fix, confirmed 115 real rows: actual
   invoice numbers, customer names, couriers, docket numbers, and
   delivery dates parsed from the stock workbook's own "Billing &
   Dispatch" sheet — genuine dispatch events, not synthetic data.
3. **Verify permissions** — no `requireRole` beyond `requireAuth` exists
   on any `/api/stock/*` route (matches `/summary`/`/products`); the new
   route follows the identical pattern.
4. **Verify what the data represents** — read `utils/stock_loader.py::_parse_dispatch_sheet()`
   in full: each row is one real shipment record (invoice date, customer,
   product, quantity, courier, docket number, delivery date/status) —
   this is genuine per-event movement data, explicitly distinct from
   Import Planning's `velocity_score` heuristic (§5), and the page's own
   copy says so.

Only after all 4 steps passed was `app/(dashboard)/stock-movement/page.tsx` written.

## 8. Import Planning Verification

Read `import_planning.py` in full before building anything. Confirmed:
`generate_import_plan()` and `allocate_capital()` do **not** use
`velocity_score` at all (only the standalone Sales Velocity tab does) —
narrowing exactly where the heuristic-labeling requirement applies.
Confirmed every function in this module reads the SQLite `stock` table,
not the live Excel source (§3) — this is the reason every tab carries a
`FreshnessNotice`. The `velocity_score` field itself was **not renamed**
(per your explicit instruction not to rename heuristic data in a
misleading way) — it is preserved verbatim in the API response and the
table column header, with an adjacent `SourceBadge kind="HEURISTIC"` and
explanatory caption instead.

## 9. Files Created

**Types**: `types/inventory.ts`, `types/import-planning.ts`, `types/tally.ts`.

**API clients**: `lib/api/import-planning.ts`, `lib/api/tally.ts`, `lib/api/tally-connect.ts`, `lib/api/live-sync.ts` (`lib/api/stock.ts` extended, see §10).

**Domain logic**: `lib/domain/import-planning.ts` (`daysSince`, `classifyStockTableFreshness`).

**Hooks**: `hooks/use-import-planning.ts`, `hooks/use-tally.ts`, `hooks/use-tally-connect.ts`, `hooks/use-live-sync.ts` (`hooks/use-stock.ts` extended, see §10).

**Shared components**: `components/import-planning/freshness-notice.tsx`.

**Feature components**:
- `components/import-planning/`: `plan-tab.tsx`, `capital-tab.tsx`, `velocity-tab.tsx`, `stock-aging-tab.tsx`, `fx-impact-tab.tsx`
- `components/tally/`: `no-data-warning.tsx`, `overview-tab.tsx`, `sales-tab.tsx`, `stock-tab.tsx`, `outstanding-tab.tsx`, `purchases-tab.tsx`, `analytics-tab.tsx`, `ai-chat-tab.tsx`

**Pages**: `app/(dashboard)/{stock,stock-movement,import-planning,tally,tally-connect,tally-sync}/page.tsx`.

**Tests**: `tests/import-planning-domain.test.ts` (5 tests), `tests/test_batch4_stock_fixes.py` (7 tests, Python).

**Project docs**: `NEXTAPP_MIGRATION_BACKLOG.md` (tracks Working Capital / CA Chat per your instruction).

## 10. Files Modified

**Frontend**:
- `lib/api/stock.ts` — added `getDispatchLog()`; the old narrow local `StockSummary` interface was replaced with the fuller one from `types/inventory.ts` (backward-compatible — `StockInForm` from Batch 2 still compiles and works unchanged, verified by the full test suite).
- `hooks/use-stock.ts` — added `useDispatchLog()`.
- `lib/domain/roles.ts` — added `STOCK_ROLES = ["md","desk4"]`, `TALLY_ROLES = ["md"]`.
- `components/ui/badge.tsx` — added `SourceBadge` (REAL/ESTIMATED/HEURISTIC/STALE).
- `components/layout/nav-config.ts` — flipped `comingSoon` to `false` for Stock Overview, Stock Movement, Import Planning, Live Tally, Sync; **added** a new "Tally Connect" item (real page, previously missing from the approved tree).
- `tests/role-permissions.test.ts`, `tests/nav-config.test.ts` — extended for the above.

**Backend** (both changes minimal, additive, and disclosed — no existing
calculation touched in either case; full justification in §11):
- `server/src/routes/stock.routes.ts` — added one read-only `GET /dispatch-log` pass-through route, identical pattern to the existing `/summary`/`/products` routes.
- `fastapi_service/routers/stock.py` — fixed a NaN-serialization bug in the pre-existing `dispatch_log()` route (§12).
- `import_planning.py` — added one new, additive helper function, `get_stock_table_last_updated()` (a single `SELECT MAX(last_updated)` query); no existing function's logic changed.
- `fastapi_service/routers/import_planning.py` — added `source_last_updated` to the 5 SQLite-backed endpoints' response envelopes only (`velocity`, `stock-aging`, `plan`, `capital-allocation`, `fx-impact`).

## 11. Bugs Found

**One real, previously-undiscovered bug**, found during the "verify the
API still works" step your instructions required before building Stock
Movement: `fastapi_service/routers/stock.py::dispatch_log()` pre-existed
but had never been called by anything (confirmed by grep — no Express
route, no `web/` page) until this batch tried it. Calling it against real
data threw `ValueError: Out of range float values are not JSON
compliant: nan` — a blank "Delivery Date"/"Remarks" cell (for shipments
still in transit) becomes pandas float `NaN`, which Starlette's
`JSONResponse` (`allow_nan=False`) rejects outright.

## 12. Bugs Fixed

Fixed at the API boundary only, in `fastapi_service/routers/stock.py`:
`df.astype(object).where(pd.notnull(df), None)` before
`.to_dict(orient="records")`, converting NaN/NaT to `None` (→ JSON
`null`). `utils/stock_loader.py`'s parsing logic itself was **not**
touched. Re-verified live: `GET /api/stock/dispatch-log` now returns all
115 real rows correctly (valid dates as ISO strings, `null` for
undelivered shipments' blank fields). Regression test:
`tests/test_batch4_stock_fixes.py::TestDispatchLogNanFix` (4 tests,
including one that replays the exact `jsonable_encoder` + strict
`json.dumps(allow_nan=False)` pipeline that originally failed).

## 13. Tests Added

**Frontend** (5 new): `tests/import-planning-domain.test.ts` — freshness
day-count math, null-timestamp handling, the 7-day REAL/STALE threshold,
and a regression guard on the exact currently-known-stale value. Plus 4
extended assertions in `tests/role-permissions.test.ts` and
`tests/nav-config.test.ts` (STOCK_ROLES, TALLY_ROLES, the 6 newly-real
routes, Tally Connect's presence).

**Backend** (7 new, Python): `tests/test_batch4_stock_fixes.py` —
4 tests guarding the dispatch-log NaN fix (including one that calls the
actual route function and replays FastAPI's real serialization pipeline)
+ 3 tests guarding the new freshness helper (returns a string, matches an
independently-written SQL query, and confirms the addition is purely
additive to `get_sales_velocity()`'s existing columns).

## 14. Total Tests

**Frontend: 120/120 passing** — 111 carried forward from Batches 1-3
(unchanged, still green) + 9 new this batch (5 domain + 4 role/nav
extensions). **Backend: full existing Python suite still passes (exit
code 0) + the new 7-test file passes in isolation** (`tests.test_batch4_stock_fixes`,
verbose run: 7/7 OK). Zero failures, zero skipped in either suite.

## 15. TypeScript Result

`npx tsc --noEmit` → 0 errors. One round of fixes needed: `ImportPlanRow`
and `CapitalProductAllocation` needed an explicit index signature to
satisfy `DataTable`'s generic `Record<string, unknown>[]` prop — an
additive type fix, not a logic change.

## 16. Lint Result

`eslint` → 0 errors, 0 warnings, clean on the first attempt.

## 17. Build Result

`next build` succeeds. **27 routes** compiled (21 from Batches 1-3 + 6
new: `/stock`, `/stock-movement`, `/import-planning`, `/tally`,
`/tally-connect`, `/tally-sync`), all static-prerendered except the two
pre-existing dynamic detail routes.

## 18. Known Limitations

1. **Desk4 (Stock) live-login not verified** — same accepted-limitation
   pattern as desk1/desk2 (Batch 2) and desk3 (Batch 3): I verified `md`
   end-to-end with a real login and real bearer token against all 17 new
   endpoints, and confirmed `desk4`'s frontend allow-list only by
   cross-reference with `web/src/App.tsx`'s legacy `RoleRoute` (no
   backend `requireRole` exists on `/api/stock/*` to cross-check against,
   since it's open to every desk there). Per your standing instruction,
   no real credentials were reset to test this live.
2. **No live visual browser pass** — same limitation as every prior
   batch: the Claude browser extension wasn't connected this session.
   Verification here is build + typecheck + lint + 120 frontend tests +
   7 backend tests + direct HTTP checks against the live backend for all
   17 endpoints (§7's Stock Movement verification chain included), not a
   screenshot-level check.
3. **Two dev-environment process quirks worked around this session, not
   backend defects**: an orphaned FastAPI process on port 8000 (started
   earlier this session, before my `import_planning.py`/`stock.py`
   changes) had to be killed and restarted before it would serve the
   fixed code; the same happened for an orphaned Express process on port
   4000. Both were verified killable (unlike a documented stuck process
   from an earlier phase) and a fresh instance confirmed the fixes live.
4. **Tally Connect and Sync require an actual running TallyPrime instance
   with its HTTP server enabled** to show non-empty/connected states —
   this is real, expected behavior carried over unchanged from `web/`,
   not a migration gap.
5. The FX Impact tab's "30% USD-linked" and Sales Velocity's "10%
   monthly consumption" assumptions are pre-existing, unchanged
   `import_planning.py` constants — flagged as ESTIMATED in the UI, not
   altered or second-guessed.

## 19. Deferred Functionality

Tracked explicitly in `NEXTAPP_MIGRATION_BACKLOG.md` per your
instruction — **Working Capital** (→ Financial Operations, your stated
preference) and **CA Chat** (→ AI / Financial Intelligence, your stated
preference). Neither was touched this batch; both remain real, working,
unmodified features in `web/`.

## 20. Batch 5 Readiness Checklist

Per your 8-tier priority list, Batch 5 = **Priority 5** (per your
approved navigation structure, likely Intelligence: Analytics, Quarter
Validation, Predictions, Reports, Presentation Maker, Doc Reader).

- [x] Batches 1-4 complete, tested, and reviewed.
- [x] `SourceBadge` (REAL/ESTIMATED/HEURISTIC/STALE) is now a reusable
  primitive for any future page that mixes real, modeled, and stale data
  — should be reused rather than reinvented in later batches with similar
  concerns (e.g. Forecasting, which `INVENTORY_AGENT_CAPABILITY_REPORT.md`
  already flags as having its own estimated/stale components).
- [x] The "verify API → verify data → verify permissions → verify
  meaning → only then build" checklist you gave for Stock Movement
  worked well and surfaced a real bug — worth applying to any other
  batch item that (like Stock Movement) has a real API but no dedicated
  legacy page.
- [x] `NEXTAPP_MIGRATION_BACKLOG.md` established as the durable home for
  deferred-but-tracked features — extend this table rather than creating
  a new tracking mechanism if more deferrals come up.
- [ ] **Not yet done, will happen at the start of Batch 5**: a fresh
  re-read of `Analytics.tsx`, `QuarterValidation.tsx`, `Predictions.tsx`,
  `Reports.tsx`, `PresentationMaker.tsx`, `DocReader.tsx`'s current
  source and their Express routes/role gates, per your standing
  instruction to audit before coding each batch.
- [ ] Desk1/desk2/desk3/desk4 live-login verification (accepted
  limitation, carried across Batches 2-4) — flagged for final QA, not
  started without explicit go-ahead.
- [ ] Live visual browser pass — recommend before final sign-off, not
  blocking Batch 5.
- [ ] Working Capital / CA Chat (§19) — still deferred, not forgotten;
  tell me when they should be scheduled.

**STOPPING HERE per your instruction — Batch 5 not started. Waiting for
your review.**

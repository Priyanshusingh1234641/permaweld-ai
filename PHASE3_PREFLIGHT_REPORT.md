# PHASE3_PREFLIGHT_REPORT.md

Fresh verification against current source this session (not assumed from prior docs),
per the 9 required checks.

---

## 1. Inventory data source

`data/stock/stock_data.xlsx` (live, Excel) — 140 products across 5 categories (CTRL,
MAGNA, OMEGA, TLV, VELPLEX). Confirmed via `utils/stock_loader.get_combined_stock_df()`.
A SECOND, separate inventory data source also exists: `data/permaweld.db`'s `stock`
table (SQLite, Tally-derived) — 120 rows, `last_updated` timestamps around 2026-05-19
(~107 days stale relative to today, 2026-09-03). These are NOT the same dataset and are
NOT guaranteed to agree — see §5 of the capability report for which capability uses which.

## 2. Inventory loader

`utils/stock_loader.py` — confirmed functions: `load_stock_data()`,
`get_combined_stock_df()`, `get_dispatch_df()`, `get_product_list()`,
`get_product_details()`, `get_stock_summary()`, `update_stock_dispatch()` (a **write**
function — not used by this phase's read-only agent). All live, all reachable from
`fastapi_service/routers/stock.py`.

## 3. Inventory schema

`get_combined_stock_df()` columns (confirmed empirically): `category`, `sub_category`,
`product_name`, `pack`, `grade`, `size`, `qty_in`, `dispatched`, `current_stock`. **No
price/rate/value field exists in this source** — confirmed by inspection and consistent
with `get_stock_summary()`'s `total_value` field being hardcoded to `0` (not computed).
The `dispatched` column is almost entirely empty (1 of 140 rows populated) — **not a
reliable movement signal**.

`get_dispatch_df()` columns (separate, reliable movement source): `sl_no`, `inv_date`,
`inv_no`, `customer`, `delivery_place`, `product`, `qty`, `courier`, `dkt_no`,
`dkt_date`, `delivery_date`, `remarks`, `qty_display`, `sheet_name`. 115 real dispatch
line items, covering 43 of the 140 products, dated 2026-04-01 through 2026-06-26.

`data/permaweld.db`'s `stock` table columns: `id`, `product_name`, `category`,
`quantity`, `rate`, `value`, `closing_bal`, `last_updated` — **this is the only source
with a monetary value field**.

## 4. Stock movement data availability

Confirmed available and reliable: `utils/stock_loader.get_dispatch_df()` — 115 rows, 43
unique products, real dates. This is the basis for any movement/slow-moving/fast-moving
analysis in this phase — NOT the unreliable `dispatched` column on the stock DataFrame.

## 5. Existing forecasting capabilities

`forecasting.py::predict_stock_demand()` — confirmed live and returns real (if stale)
data: reads `data/permaweld.db`'s `stock` table (120 rows, ~107 days stale), computes
`monthly_demand_est = value * 0.15 / (rate + 1)` — **this formula is a fixed-percentage
assumption, not derived from real historical dispatch velocity** (same class of caveat
as Phase 2's `smart_accounts.py` expense estimates). `days_remaining` and `urgency` are
derived from that estimate. Reachable live via `fastapi_service/routers/forecasting.py::demand`
(`GET /api/forecasting/demand`).

## 6. Outstanding endpoint

`GET /api/accounts/outstanding` (Express) → `GET /accounts/outstanding` (FastAPI) →
`smart_accounts.calculate_outstanding_analysis()`. Confirmed still wired exactly as
documented in Phase 2/2.5 — no drift.

## 7. Outstanding data source

`data/desk3_accounts/outstanding_data.xlsx`, "Bills Receivable" sheet — unchanged since
Phase 2.5, 75 real bill rows.

## 8. Aging data structure

Confirmed columns present in the real source: `(< 30 days )`, `30 to 60 days`,
`60 to 90 days`, `90 to 180 days`, `180 to 360 days`. **No `>360 days` column exists in
this file** (unchanged finding from Phase 2.5).

## 9. Aging bucket logic — the whitespace bug, re-investigated precisely

**Confirmed, precisely, this session.** The real column text, lowercased, is
`'(< 30 days )'` (a space between `(` and `<`, and another before `30`).
`smart_accounts.py` line 192's three match conditions —
`"<30" in c`, `"0-30" in c`, `"(<30" in c` — **all fail** against this exact text
(verified directly: none of the three substrings appear in `'(< 30 days )'`). Every
other aging bucket's keyword (`"30-60" or "30 to 60"`, etc.) matches correctly — this is
isolated to the `< 30 days` bucket only.

**Confirmed the fix is present in Phase 2.5's fix** (line 175, `header=0`) — that fix is
unrelated to and does not resolve this separate bug.

**Reachability**: confirmed reachable from the live endpoint —
`calculate_outstanding_analysis()`'s `aging` dict (line 533's loop) only includes
buckets that survived the `col_map` rename, so the live `GET /api/accounts/outstanding`
response's `aging` object is missing its `"0-30"` key today.

**Does it affect `total_outstanding`?** No — confirmed again this session:
`total_outstanding` sums the `pending_amount` column directly (line 546), entirely
independent of the aging-bucket column renames.

**Aging Bug Decision**: all five conditions required to fix it in Phase 3 are met —
(1) root cause confirmed precisely above; (2) the fix is a single additional `or`
clause; (3) `total_outstanding` is provably unaffected (different code path); (4) every
individual bucket, including the previously-missing one, can be independently
recomputed from the raw file and compared; (5) regression tests will be run before
this is considered done. **Decision: fix it in Phase 3** — see
`AGING_ANALYSIS_REPORT.md` for the fix and its verification.

---

## Summary

| Item | Status |
|---|---|
| Inventory data source | Confirmed, real, live (Excel) — but no value field |
| Inventory loader | Confirmed, `utils/stock_loader.py`, live |
| Inventory schema | Confirmed, quantity/category-based only |
| Stock movement data | Confirmed available via `get_dispatch_df()`, NOT the `dispatched` column |
| Forecasting | Confirmed live but stale (~107 days) and formula-estimated, not velocity-derived |
| Outstanding endpoint | Confirmed unchanged since Phase 2.5 |
| Outstanding data source | Confirmed unchanged since Phase 2.5 |
| Aging data structure | Confirmed — 5 buckets exist, no 360+ bucket |
| Aging bucket logic | **Confirmed bug, reachable, decision: fix in Phase 3** |

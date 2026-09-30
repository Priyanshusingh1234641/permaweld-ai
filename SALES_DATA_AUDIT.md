# SALES_DATA_AUDIT.md

## Sales data source

DATA SOURCE: `data/desk1_sales/sales_data.xlsx` — a single Excel workbook, one sheet per
fiscal year.
LOADER: `utils/sales_loader.py` — `get_available_years()`, `load_register_by_year(year)`
(dynamic header-row auto-detection per sheet, real, live, used throughout
`fastapi_service/`).
DATABASE/FILE: Excel only — no SQL/SQLite involvement for this source.

## Actual fields (confirmed by reading real data this session)

Present in every year's sheet: `date`, `client_name`, `consignee`, `voucher_no`,
`narration`, `quantity`, `rate`, `value`, `gross_total`, `product`, `salesperson`,
`product_category`, `year`, plus per-category value columns (`omega`, `magna`,
`tlv_sales`, `ctrl`, `valv`, `ctrl_service`, `service` — presence varies slightly by
year, e.g. `2022-23` also has `address`; `2024-25`+ adds `buyer`; `2025-26`+ adds
`order_no`, `Terms of Payment`, `Other References`, `Terms of Delivery`).

- **Customer fields**: `client_name` (primary), `consignee`, `buyer` (2024-25+) — these
  can differ (bill-to vs ship-to vs order-placed-by), not unified into one canonical
  customer identity anywhere in the loader.
- **Product fields**: `product` (free-text product/service description), `product_category`
  (one of 12 real observed values — see below).
- **Invoice fields**: `voucher_no`, `date`, `narration`.
- **Revenue fields**: `value`, `gross_total` (both populated; `gross_total` is the one
  used consistently elsewhere in the codebase, e.g. `smart_accounts.py`).
- **Quantity fields**: `quantity`, plus an `Alt. Units` column in some years (not
  consistently present).
- **Salesperson field**: `salesperson` — **confirmed 100% empty across all 3,309
  records** (directly checked this session). Any salesperson-based breakdown is not
  possible with real data.

## Record count, date range, freshness

CONFIRMED THIS SESSION (not assumed):
- **3,309 total records** across 5 fiscal-year sheets (2022-23: 797, 2023-24: 841,
  2024-25: 761, 2025-26: 751, 2026-27: 159 — the last being the current, partial year).
- **Date range: 2022-04-01 to 2026-06-10** (overall, across all years combined).
- **Freshness**: most recent record is 2026-06-10 — **~85 days (≈2.8 months) stale**
  relative to today (2026-09-03). The current-year sheet (2026-27) has only 159 records,
  consistent with a partial, not-yet-complete fiscal year rather than missing data.
- **506 unique clients**, **304 unique products** across all years.
- **Product categories** (real counts): OMEGA 1,785, CHARGES 480, SERVICE 337, MAGNA 247,
  TLV 180, OTHER 139, AUDIT 61, VALV 40, THERMOGRAPHY 30, FINALLOY 6, CTRL 3, VELPLEX 1.

---

## Existing agent: `agents/sales_agent.py`

### 1. Is it currently live?
**No.** Confirmed by grep: zero references to `sales_agent`/`SalesAgent` anywhere in
`fastapi_service/` or `server/src/`.

### 2. Is it used by the production application?
**No** — same evidence as above. It's reachable only from the dead root `orchestrator.py`
(itself confirmed broken since Phase 1) and the standalone, confirmed-broken `api/main.py` CLI.

### 3. Does it work with real data?
**No — confirmed to crash, not just produce wrong output.** `load_data()` calls
`pd.read_excel(DESK1_FILE)` with no `sheet_name` and no `header` argument. Tested
directly this session: this naive call returns the **first sheet only**
(1,439 rows — not the multi-year total), with garbage column names
(`'PERMAWELD PVT LTD.'`, `'Unnamed: 1'`, ...) because the real header row is not at row 0.
`get_summary()`'s very first line, `df[df["status"] == "won"]`, then raises
**`KeyError: 'status'`** — confirmed by direct reproduction. This is not a subtle
wrong-output bug like the outstanding-aging issue; it is an immediate crash on first
real invocation.

### 4. Which schema assumptions are wrong?
Every field `get_summary()`/`get_pending_orders()` references is absent from the real
data: `status`, `order_value`, `transit_status`, `stock_status`, `order_complete`. The
real schema has `gross_total`/`value` (not `order_value`), no order/PO lifecycle status
field at all (`status`/`won`/`lost`/`pending` don't exist in sales data — that concept,
if it exists anywhere, belongs to the *tender* data, not sales), no transit or stock
fields (sales records are completed transactions, not in-flight shipments — that data,
where it exists, lives in `utils/stock_loader.get_dispatch_df()`, an entirely different
file).

### 5. Can any logic be safely reused?
**No business logic is reusable as-is** — every field access would need to be rewritten
against a different schema, at which point it would no longer be "the existing logic,"
it would be a rewrite. What IS reusable is the *shape* of a couple of ideas
(top-product-by-frequency, a pending/urgent-issues framing) — but Phase 4's
`SalesIntelligenceAgent` implements these fresh against `utils/sales_loader.py`'s real
schema rather than adapting this file, consistent with how Phase 2's `FinancialAgent`
was built fresh against real sources rather than adapting the old
`agents/financial_agent.py`.

**Decision, per instructions: `agents/sales_agent.py` is NOT fixed and NOT registered.**
It remains exactly as it was — broken, undocumented-as-fixed, unreachable from the live
app — consistent with Phase 1/2/3's treatment of the other confirmed-broken legacy
agents (`agents/tender_agent.py`, `agents/data_analysis_agent.py`).

# INVENTORY_AGENT_CAPABILITY_REPORT.md

## Inventory data source

DATA SOURCE: `utils/stock_loader.py` (live Excel path — the primary source)
FILE / DATABASE: `data/stock/stock_data.xlsx`
LOADER: `get_combined_stock_df()`, `get_stock_summary()`, `get_dispatch_df()`,
`get_product_list()`, `get_product_details()`
ACTUAL FIELDS: `category`, `sub_category`, `product_name`, `pack`, `grade`, `size`,
`qty_in`, `dispatched` (unreliable — see below), `current_stock`
NUMBER OF RECORDS: 140 products
DATA FRESHNESS: live — reflects the current state of `stock_data.xlsx` on disk (no
caching beyond the process lifetime; `FastAPI` layer caches for 60s)
LIVE: YES

A SECOND source exists, used only for the one capability the primary source cannot
provide (monetary value):
DATA SOURCE: `data/permaweld.db`'s `stock` table (SQLite, Tally-derived)
LOADER: none dedicated — read directly via `sqlite3`/`pandas.read_sql`, same pattern
`forecasting.py` uses
FIELDS: `product_name`, `category`, `quantity`, `rate`, `value`, `closing_bal`,
`last_updated`
NUMBER OF RECORDS: 120 rows
DATA FRESHNESS: **stale** — `last_updated` timestamps around 2026-05-19, ~107 days
before today (2026-09-03); only refreshed by an on-demand sync
(`POST /api/live-sync/sync`), never automatically
LIVE: YES (the table has real data), but STALE

A THIRD, reliable movement source: `utils/stock_loader.get_dispatch_df()` — 115 real
dispatch line items, 43 unique products, dated 2026-04-01 to 2026-06-26 (also stale
relative to today, but real transaction history, not synthetic).

---

## Inventory capabilities — verified against real data, not assumed

| Capability | Available? | Basis |
|---|---|---|
| Current Stock Analysis | **YES** | `get_combined_stock_df()` / `get_stock_summary()` — live, real, 140 products |
| Low Stock Detection | **YES** | `get_stock_summary()`'s `low_stock`/`out_of_stock` counts — live, real, already used by `BusinessMonitoringAgent` in Phase 2 |
| Excess Stock Detection | **PARTIAL / DERIVED** | No formal "excess" reference (max stock level, reorder ceiling) exists anywhere in the data. Implemented as a deterministic heuristic instead: products with high `current_stock` AND zero recorded dispatches in the 115-row movement log — clearly labeled as a heuristic definition, not a formal excess-inventory model |
| Stock Value Analysis | **YES, but from the SQLite source only** | The live Excel source has no rate/value field at all (confirmed: `get_stock_summary()['total_value']` is hardcoded `0`, not computed). `data/permaweld.db`'s `stock` table does have `rate`/`value` — used for this capability specifically, labeled `data_quality: "real but stale (~107 days)"` and `source: "data/permaweld.db (SQLite)"`, distinctly from the live Excel-sourced capabilities |
| Slow Moving Stock | **YES** | Cross-reference `get_combined_stock_df()`'s 140 products against `get_dispatch_df()`'s 43 dispatched products — the 97 products with zero recorded dispatches are flagged slow/no-movement (with the caveat that "no record in this log" isn't proof of zero real-world demand — the log itself only covers a ~3-month window) |
| Fast Moving Stock | **YES** | Same dispatch log, ranked by total dispatched quantity per product — real |
| Stock Movement Analysis | **YES** | `get_dispatch_df()` directly — real, 115 transactions, by date/product/customer |
| Stock Forecasting | **YES, but labeled estimated + stale** | `forecasting.py::predict_stock_demand()` — real row-level data (120 SQLite rows) but the demand figure itself is a fixed-percentage formula (`value * 0.15 / (rate+1)`), not derived from real historical velocity, and the source table is ~107 days stale |
| Reorder Recommendations | **YES, DERIVED** | Built from two real signals combined deterministically: (a) low/out-of-stock status (`get_stock_summary()`, live) + (b) recent real dispatch activity (`get_dispatch_df()`) — a product that is out of stock AND has real recent dispatch history is a stronger reorder signal than one that's merely showing 0 with no sales history at all. `forecasting.py`'s `restock_by`/`urgency` fields are also surfaced as a secondary, explicitly-labeled-estimated signal where available |

## What is real vs. estimated (the honesty table, per the Financial Agent's established pattern)

| Field | Real or estimated? |
|---|---|
| `current_stock`, `qty_in`, category/product identity | Real |
| Dispatch log (`get_dispatch_df()`) | Real |
| Stock `rate`/`value` (SQLite) | Real, but stale (~107 days) |
| `low_stock`/`out_of_stock` counts | Real (existing `<5`-unit rule baked into `get_stock_summary()`) |
| `monthly_demand_est`, `days_remaining`, `restock_by`, `urgency` (`forecasting.py`) | **Estimated** — fixed-percentage formula, not real velocity |
| "Excess stock" classification | **Heuristic** — high stock + zero log-recorded dispatch, not a formal model |
| `get_stock_summary()['total_value']` | Hardcoded `0` in the existing function — never surfaced by this agent as if real |

## Capabilities NOT implemented

None of the 9 possible capabilities are entirely unavailable — every one has at least a
real-data-grounded implementation, with clear labeling where the underlying figure is an
estimate or comes from a staler/separate source. Where a specific request cannot be
served (e.g. a product with no dispatch history at all, or the SQLite stock table being
unreachable), the agent returns `DATA_NOT_AVAILABLE` for that specific field rather than
fabricating a number.

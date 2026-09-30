# DATA_SCHEMA_AUDIT.md

Documents actual data schemas as used by the live loaders vs. what non-live consumers
expect. Column names below are quoted directly from source (grep'd in this session,
line numbers cited). No fixes were made — this is documentation only, per Phase 1 rules.

---

## SALES

Actual Source:
`data/desk1_sales/sales_data.xlsx` (multi-sheet workbook, variable header row —
`utils/sales_loader.py` auto-detects the header row per sheet)

Actual fields (after `utils/sales_loader.py`'s own rename step, lines 160–175):
```
date
client_name
voucher_no
gross_total
quantity
rate
value
salesperson
narration
omega / magna / (other per-category value columns, category-name-keyed)
```
Data type: `date` parsed as datetime; numeric columns coerced via `pd.to_numeric`.

Which services consume this schema (all agree — no mismatch here):
- `fastapi_service/routers/sales.py`
- `fastapi_service/routers/overview.py`
- `fastapi_service/routers/analytics.py`
- `fastapi_service/routers/client.py`
- `fastapi_service/routers/search.py`
- `fastapi_service/routers/data_entry.py` (duplicate-check + entry)
- `agents/orchestrator.py::SalesAgent` (rule-based, part of the live Command Center)

Agent that does NOT agree:
`agents/sales_agent.py` (lines 31–48) expects: `status`, `order_value`, `product`,
`transit_status`, `stock_status`, `order_complete`, `client_name` — reads the file with a
bare `pd.read_excel(DESK1_FILE)`, no header-row detection, no rename step.

STATUS: **SCHEMA MISMATCH** — `agents/sales_agent.py` vs. every live consumer.
This agent is confirmed NOT reachable from the live app (see LIVE_SYSTEM_MAP.md), so this
mismatch currently causes no live failures, but it means the file cannot be safely
revived or adapted without a rewrite of its column expectations.

---

## TENDER

Actual Source:
`data/desk2_tender/tender_data.xlsx` (+ `tender_data2024-25.xlsx` archive)

Actual fields (after `utils/tender_loader.py`'s rename step, lines 115–118):
```
tender_value
po_status
client_name
quantity
invoice_amount
no_of_days
```
(plus AI-learned column mappings cached in `data/tender_mapping.json` for columns not
covered by the static rename rules — see `utils/tender_loader.py::ai_learn_structure`)

Which services consume this schema (all agree):
- `fastapi_service/routers/tender.py`
- `fastapi_service/routers/analytics.py` (indirectly)
- `fastapi_service/routers/alerts.py` (pending-PO alerts)
- `agents/orchestrator.py::TenderAgent` (rule-based, live)

Agent that does NOT agree:
`agents/tender_agent.py` (lines 29–61) expects: `actual_cost`, `estimated_cost`,
`actual_manpower`, `allocated_manpower`, `po_received` (boolean), `submitted_on_time`
(boolean), `current_year_po`, `tender_value`, `client_name` — a cost/manpower-variance
schema not produced by `utils/tender_loader.py` at all.

STATUS: **SCHEMA MISMATCH** — `agents/tender_agent.py` vs. every live consumer.
Not reachable from the live app; same caveat as `sales_agent.py` above.

---

## INVENTORY / STOCK

Actual Source:
`data/stock/stock_data.xlsx`

Actual fields (after `utils/stock_loader.py`'s rename step, lines 307–318):
```
sl_no
inv_date
inv_no
customer
delivery_place
product
qty
courier
dkt_no
dkt_date
delivery_date
remarks
```
(This is dispatch/logistics-shaped, not a simple product/quantity/warehouse/value table —
worth flagging for anyone assuming a conventional "inventory" schema.)

Which services consume this schema:
- `fastapi_service/routers/stock.py`
- `fastapi_service/routers/overview.py`
- `fastapi_service/routers/alerts.py`
- `fastapi_service/routers/data_entry.py`
- `fastapi_service/routers/invoices.py` (`update_stock_dispatch`, auto-deduction on invoice creation)

No competing/mismatched consumer of this specific file was found in this pass.

STATUS: **NO MISMATCH FOUND** for this file (only one schema-producing path exists;
`agents/sales_agent.py` references `stock_status` as a column on the *sales* file, not
this one — see SALES section above).

---

## FINANCIAL / BILLING / OUTSTANDING

Actual Source:
`data/desk3_accounts/billing_data*.xlsx`, `data/desk3_accounts/outstanding_data.xlsx`

Actual fields: `utils/billing_loader.py` and `utils/outstanding_loader.py` were checked
for an explicit static rename map and **none was found** (`grep` for `rename[...] =` or a
literal `columns = [...]` returned no matches in either file) — both loaders appear to
rely on more dynamic column-detection logic than `sales_loader.py`/`tender_loader.py`/
`stock_loader.py` do. The canonical billing accessor used across the live app is actually
`fastapi_service/services/data_helpers.py::load_billing_df()`, which delegates to
`agents/accounts_agent.py::_load_billing()` rather than `utils/billing_loader.py` directly.

STATUS: **UNCONFIRMED SCHEMA** — the exact column names for billing/outstanding were not
independently re-derived in this pass (this would require reading
`agents/accounts_agent.py::_load_billing` and `utils/outstanding_loader.py` in full,
which was out of scope for this quick re-verification). This is flagged as an open item,
not assumed safe.

Which services consume it: `fastapi_service/routers/overview.py`,
`fastapi_service/routers/accounts.py`, `alerts.py`, `client.py`, `data_entry.py`,
`predictions.py`, `search.py` — all via the same `load_billing_df()`/`_load_billing()`
path, so there is no cross-consumer mismatch confirmed, only an unconfirmed schema.

---

## TALLY

Actual Source:
`data/tally_exports/tally_sales.xlsx` (only file present; `tally_purchases.xlsx`,
`tally_stock.xlsx`, `tally_outstanding.xlsx` are referenced by code but absent on disk)

**Two independently-maintained loaders produce two different schemas for the same
underlying Tally concepts:**

`utils/tally_loader.py` (line 47, 65–87, 198) produces:
```
client_name   (renamed from "particulars" or "party")
gross_total   (renamed from "value", "debit", or "credit")
```

`tally_master.py` (lines 78–91, 137–143) produces:
```
party
amount        (computed from "debit" or "credit")
```

Which services consume which:
- `fastapi_service/routers/tally.py::sales` — uses `utils/tally_loader.py::load_tally_sales`
  (the `client_name`/`gross_total` schema)
- `fastapi_service/routers/tally.py::overview/purchases/analytics` — uses `tally_master.py`
  functions (the `party`/`amount` schema)

Both are called from the **same router file**, on different endpoints.

STATUS: **SCHEMA MISMATCH** (confirmed, and already flagged by the codebase's own author —
a comment in `fastapi_service/routers/tally.py` explicitly warns not to mix the two).
This is a live, currently-active mismatch risk (both schemas are in production use, just
on different endpoints) rather than a dead-code-only issue like the sales/tender agents
above — it is the highest-priority schema item in this audit.

---

## CUSTOMERS / PRODUCTS

Actual Source: no single dedicated "customers" or "products" master table was found.
Customer identity is the `client_name` field embedded in the sales/tender/billing files;
product identity is the `product` field in sales/stock files. `data/permaweld.db`
(the Tally-derived SQLite DB) does define `customers` and `products` tables via
`database_builder.py`, but that DB is only read by `live_sync.py`, which is not on the
live scheduled path (see LIVE_SYSTEM_MAP.md).

STATUS: **NO DEDICATED MASTER DATA MODEL** — customer/product identity is implicit and
duplicated across every source file rather than centrally defined. Not a "mismatch"
between two schemas so much as an absence of one canonical schema at all. Worth flagging
for anyone building a future customer- or product-centric agent.

---

## Summary of mismatches found

| Data domain | Mismatch | Severity | Live impact today |
|---|---|---|---|
| Sales | `agents/sales_agent.py` vs. everything else | High (would break on use) | None — agent unreachable |
| Tender | `agents/tender_agent.py` vs. everything else | High (would break on use) | None — agent unreachable |
| Tally | `utils/tally_loader.py` vs. `tally_master.py` | High | **Yes** — both schemas actively used on different live endpoints of the same router |
| Stock | none found | — | — |
| Billing/Outstanding | schema unconfirmed (not a cross-consumer mismatch, but undocumented) | Medium | Unknown — needs a follow-up read of `agents/accounts_agent.py` and `utils/outstanding_loader.py` |
| Customers/Products | no canonical master schema exists | Medium (architectural gap, not a bug) | N/A |

No fixes were applied. This document is input for a future phase's schema-reconciliation
work, not a to-do list executed now.

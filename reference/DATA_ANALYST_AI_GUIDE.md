# Data Analyst AI — business guide + data dictionary

MASTER TASK v3, Part 3. Read this before trusting (or asking the owner to trust) any answer
from `query_metric` / the "ask a business question" JARVIS flow.

## What this is

A general-purpose metrics tool (`agent_core/analytics_store/query_metric.py`, wired into JARVIS
as `query_metric`, md-only, typed + voice) over the DuckDB analytics store
(`agent_core/analytics_store/`) — a rebuildable projection off the real Tally historical store,
not a second independently-synced copy of anything. Every number it returns is computed by code
(DuckDB SQL), never guessed by the AI model — the model's job is to pick the right metric/
dimension/period and explain the result, never to compute one itself.

## Metrics — what each one actually means

| Metric | Reads from | Meaning | Reliability |
|---|---|---|---|
| `sales_amount` | `sales_detail_lines` | Line-item (product) value of vouchers that have a stock line. Generally GST-exclusive. | Reliable for product/customer/state/period breakdowns. **Slightly less than the true company-wide Sales Register total** — service-only invoices (no stock line) contribute nothing here. For an exact total, use the app's own Sales Register figure (independently verified against Tally's live report this session). |
| `sales_qty` | `sales_detail_lines` | Physical quantity sold. | Only meaningful within one product or one unit — mixing KGS/TUBE/No's under one sum is not a real number. |
| `purchase_amount` | `purchase` (voucher-level) for every dimension except `product_group`; `purchase_detail_lines` only for `product_group` | **Real bug fixed 2026-11-10** (Part 3 review): the line-item table undercounted a full fiscal year by ~77% (most real purchase vouchers here have NO stock line at all — confirmed live against Tally). Now reads the voucher-level Purchase Register amount directly for `none`/`customer`/`state`/`month`/`fiscal_year`. | **Matches Tally's own Purchase Register total exactly** for every dimension except `product_group` (which structurally needs line-item data and is a real, smaller, clearly-caveated subset — always read `caveat`). |
| `purchase_qty` | `purchase_detail_lines` | Physical quantity purchased (no voucher-level quantity exists to fall back to). | Same unit-mixing limitation as sales_qty. |
| `outstanding_amount` | `ledger_outstanding` | Ledger-level `$ClosingBalance`, **current only** (no historical date-scoping — Tally itself doesn't support this). **Real bug fixed 2026-11-10**: now correctly scoped to Sundry Debtors ledgers ONLY, resolved through the real Tally group hierarchy (a debtor nested under an industry sub-group is still included; a real creditor/payable — confirmed live, "Demo Customer 10" — is always excluded, even with a large balance). | **Still NOT the authoritative total.** The owner's explicit decision (STEP 2/3, this session) is that Tally's own Balance Sheet "Sundry Debtors" line is authoritative; a real, confirmed gap between that figure and this ledger-level sum exists and is documented in `reference/TALLY_ONLY_MODE_PROGRESS.md`. Use this metric ONLY for a breakdown (by customer/state), never as "the outstanding total" — always read the `caveat` field back to the user. |
| `stock_value` / `stock_qty` | `stock_item_current` | Item-level current stock value/quantity. | Same "NOT authoritative" caveat as outstanding — the dashboard's Stock Summary figure is the real total (also this session's own fix). |

## Dimensions

| Dimension | Meaning | Works with |
|---|---|---|
| `none` | Just the total. | every metric |
| `product_group` | Tally's own real stock-group hierarchy (OMEGA/MAGNA/CTRL/TLV Traps/VALVES/Primary/Services/Finalloy — see `reference/PRODUCT_NORMALIZATION_MAPPING.md` for the full, reviewable item→group list). Never a keyword guess. | sales/purchase/stock (sales/purchase via a `product_group` join; stock via its own real `parent` column directly — same hierarchy either way) |
| `customer` | Party name as it appears on the voucher/ledger (not yet canonical-identity-deduplicated in this tool — see "Known limitations" below). | sales/purchase/outstanding |
| `state` | Joined from `ledger_master.state` by exact party-name match. | sales/purchase/outstanding |
| `month` | `YYYY-MM`. | sales/purchase only (current-only metrics have no date) |
| `fiscal_year` | Indian convention, April→March (e.g. "2025-26" = 1-Apr-2025 to 31-Mar-2026). | sales/purchase only |

## Period

Either `fiscal_year` ("2025-26") or explicit `from_date`/`to_date` (YYYY-MM-DD). Omitting both
means "every record in the store" — the tool never silently assumes "this year." `is_partial_
period` is `true` whenever the requested `to_date` extends past the real latest date the
underlying table actually has data for (`data_as_of`, computed fresh every call, never
hardcoded) — e.g. asking for FY2026-27 when the relevant table's own data only goes up to its
own latest real voucher should always be read as "year to date," not a full year.

**`data_as_of` is per-metric, not one single "Tally date" — real inconsistency found and labeled
2026-11-10 (Part 3 review).** The latest SALES voucher and the latest PURCHASE voucher are
genuinely different real dates (confirmed live: 2026-10-05 vs. 2026-09-05) — neither is the same
thing as the app's broader "Tally last synced" badge shown elsewhere (which takes the latest date
across EVERY voucher type, including receipts/payments/journals, and so can be later still —
confirmed live: 2026-10-09). `query_metric`'s response now includes `data_as_of_basis`, a short
string explaining exactly what `data_as_of` means for that specific call — read it before stating
a date to the MD, and never present one of these dates as if it contradicts another.

## Known limitations (read before answering an MD question)

1. **sales_amount undercounts service-only sales** (a small, real gap — see the metric table
   above). **purchase_amount no longer has this problem for `none`/`customer`/`state`/`month`/
   `fiscal_year`** (fixed 2026-11-10, now matches Tally's own Purchase Register exactly) — only
   a `product_group` dimension/filter still falls back to the smaller line-item subset. If the MD
   asks for an exact sales total (not a breakdown), prefer the app's existing Sales Register page
   instead of this tool.
2. **outstanding_amount/stock_value are detail, not the authoritative total** — see above. Never
   state a `query_metric` outstanding/stock figure as "the" outstanding/stock position without
   also surfacing the `caveat` field. `stock_value`'s one confirmed gap against Tally's own Stock
   Summary report: the "Services" group (survey/monitoring charges) has real value in that report
   but zero/null item-level value here (consistent with how this app treats services as not
   physical stock everywhere else) — never silently forced to reconcile.
3. **`customer` dimension groups by canonical customer identity (fixed, MASTER TASK v3 Item 8a,
   2026-11-10)** — two spellings of the same real customer (e.g. "Demo Customer 41" vs "HIKAL LTD")
   now merge into one row for `sales_amount`/`purchase_amount` (`sales_detail_lines`/`purchase_
   detail_lines`/the voucher-level `purchase` table all carry `canonical_customer_id`, resolved
   at ingestion time by `agent_core.customer_identity`'s own normalization mapping — the
   returned `customer` label is that canonical customer's real display name, never the internal
   `cust_xxxxxxxx` id string). `outstanding_amount` (`ledger_outstanding`) is the one exception —
   it genuinely has no `canonical_customer_id` column, so it still groups by the raw ledger name
   as before; a question specifically about ONE customer's outstanding position should still
   prefer the existing, identity-aware `get_customer_360`/`get_outstanding_intelligence` tools.
4. **No cross-FY "partial period comparison" built in** — comparing a partial FY2026-27 YTD
   against a FULL FY2025-26 is misleading unless BOTH periods are explicitly narrowed to the
   same date range. `query_metric` does not do this automatically; the model must notice
   `is_partial_period` and ask for/apply a matching range on the comparison side, or warn the
   user the comparison isn't fair.
5. **`month`/`fiscal_year` dimensions on `outstanding_amount`/`stock_value` are a clean error**,
   not a wrong number — these tables have no date column at all (current-only snapshots).

## Data freshness

Every table's own real latest date is in `sync_freshness` (one row per table: source, updated_at,
row_count) — `query_metric`'s own `data_as_of` field is computed the same way, per-call, from the
table being queried. As of this review pass (2026-11-10, re-verified live): the latest SALES
voucher is 2026-10-05, the latest PURCHASE voucher is 2026-09-05, and the app's broader "any
voucher type" Tally-sync date (shown elsewhere, not from this tool) is 2026-10-09 — three
genuinely different real dates, see the `data_as_of_basis` note above for why that is expected,
not a bug. Outstanding/stock reflect whatever the last `run_master_sync()`/`run_stock_and_
outstanding_sync()` run captured (can be stale if those haven't run recently — see
`reference/TALLY_ONLY_MODE_PROGRESS.md`'s note on the daily scheduler's own historical gap
there; this review pass re-ran that sync live to get a current reading for the outstanding fix
above).

## See also

- `reference/PRODUCT_NORMALIZATION_MAPPING.md` — the full, reviewable product→group list.
- `/customer-identity-review` — the existing customer name/identity review page (not duplicated
  by this tool).
- `reference/TALLY_ONLY_MODE_PROGRESS.md` — the full history of why outstanding/stock totals are
  sourced from Tally's own reports, not rebuilt from records.
- `reference/MASTER_V3_PARTS_3_9_PROGRESS.md` — this Part's own build log, golden eval results.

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
| `purchase_amount` / `purchase_qty` | `purchase_detail_lines` | Same as the sales pair, for purchases. | Same limitation. |
| `outstanding_amount` | `ledger_outstanding` | Ledger-level `$ClosingBalance` for Sundry Debtors, **current only** (no historical date-scoping — Tally itself doesn't support this). | **NOT the authoritative total.** The owner's explicit decision (STEP 2/3, this session) is that Tally's own Balance Sheet "Sundry Debtors" line is authoritative; a real, confirmed gap between that figure and this ledger-level sum exists and is documented in `reference/TALLY_ONLY_MODE_PROGRESS.md`. Use this metric ONLY for a breakdown (by customer/state), never as "the outstanding total" — always read the `caveat` field back to the user. |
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
hardcoded) — e.g. asking for FY2026-27 when Tally's own data only goes up to 9-Oct-2026 should
always be read as "year to date," not a full year.

## Known limitations (read before answering an MD question)

1. **sales_amount/purchase_amount undercounts service-only sales** — see the metric table above.
   If the MD asks for an exact total (not a breakdown), prefer the app's existing Sales/Purchase
   Register page instead of this tool.
2. **outstanding_amount/stock_value are detail, not the authoritative total** — see above. Never
   state a `query_metric` outstanding/stock figure as "the" outstanding/stock position without
   also surfacing the `caveat` field.
3. **`customer` dimension groups by raw party name string, not canonical_customer_id** — two
   spellings of the same real customer (e.g. "Demo Customer 41" vs "HIKAL LTD") appear as two
   separate rows. `sales_detail_lines` DOES carry a `canonical_customer_id` column (already
   resolved at ingestion time) that a future version of this tool could group by instead — not
   done in this pass; flagged here rather than silently producing a split total. For now, a
   question specifically about ONE customer should use the existing, identity-aware
   `get_customer_360`/`get_sales_intelligence` tools instead, which already resolve this
   correctly.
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
table being queried. As of this file's generation (2026-11-05): sales/purchase data runs through
9-Oct-2026 (the real last voucher this Tally backup copy has); outstanding/stock reflect
whatever the last `run_master_sync()`/`run_stock_and_outstanding_sync()` run captured (can be
stale if those haven't run recently — see `reference/TALLY_ONLY_MODE_PROGRESS.md`'s note on the
daily scheduler's own historical gap there).

## See also

- `reference/PRODUCT_NORMALIZATION_MAPPING.md` — the full, reviewable product→group list.
- `/customer-identity-review` — the existing customer name/identity review page (not duplicated
  by this tool).
- `reference/TALLY_ONLY_MODE_PROGRESS.md` — the full history of why outstanding/stock totals are
  sourced from Tally's own reports, not rebuilt from records.
- `reference/MASTER_V3_PARTS_3_9_PROGRESS.md` — this Part's own build log, golden eval results.

# Smart Stock System — Architecture Audit

Read-only audit. No code was changed to produce this document. All claims are sourced from the files named below, read in full this session unless otherwise noted.

## 1. Opening stock source

`utils/stock_loader.py::_parse_stock_sheet()` parses the live stock Excel workbook, per product-family section (OMEGA / CTRL / TLV sheets). The **Opening** figure is the sheet's `qty_in` column — a manually entered value per product row, not derived from anything else.

## 2. Current stock source

Same sheet, same function: the **Balance** column → `current_stock`. This is also a raw entered value. The only place it is ever *derived* rather than trusted as-entered is a single fallback:

```python
if balance == 0 and qty > 0:
    balance = qty - disp
```

i.e. if a row's balance was left at 0 but an opening quantity exists, the loader backfills `balance = qty_in - dispatched`. In every other case, `current_stock` is exactly what was typed into the sheet — it is **not** guaranteed to equal `qty_in - dispatched`.

## 3. Dispatch / stock-movement source

Two candidate sources exist, and they are not equally reliable:

- The stock sheet's own `dispatched` column — confirmed **unreliable**: `agent_core/agents/inventory_agent.py`'s own code comment states only 1 of 140 rows has this column populated on the combined stock dataframe.
- A separate **Dispatch Log** sheet, parsed by `_parse_dispatch_sheet()` and exposed via `agent_core/agents/_shared_inventory_data.py::load_dispatch_df()`, which that module's own docstring calls **"the ONLY reliable movement source."**

Any Smart Stock feature that needs real movement data must read the Dispatch Log, not the stock sheet's `dispatched` column.

## 4. Can Opening − Dispatched = Current be relied on?

**No, not in general.** As shown in §2, `current_stock` is the raw entered Balance value except in the one zero-balance fallback case. There is no reconciliation check anywhere in the codebase that verifies `qty_in - dispatched == current_stock`, and given the Dispatch Log is the only reliable dispatch source while the stock sheet's own `dispatched` column is 99%+ empty, the two numbers frequently cannot even be compared directly for the same row. A "Smart Stock" feature must not present this identity as something the system already guarantees — it doesn't.

## 5. Stock movement history

The Dispatch Log (§3) is the only real movement history, and it is what the migrated Stock Movement page (Batch 4) is built on. There is **no historical snapshot of `current_stock` over time** anywhere: the SQLite `stock`/`products` tables hold a single current snapshot (both last-synced `2026-05-19 12:32`, confirmed via direct query this session), and `sync_log` is an event log of sync runs, not a value-history table. This mirrors the identical finding for Outstanding (see `OUTSTANDING_INTELLIGENCE_AUDIT.md`) — neither domain has day-over-day history.

## 6. Low stock detection

The per-product definition lives in `utils/stock_loader.py::get_stock_summary()`:

```python
oos = int((cs <= 0).sum())
low = int(((cs > 0) & (cs < 5)).sum())
```

`out_of_stock` = `current_stock <= 0`. `low_stock` = `0 < current_stock < 5`. This is a **flat, non-configurable cutoff of 5 units applied identically to every product**, regardless of category, typical order size, or sales velocity — a bolt that sells 2 units/month and a bolt that sells 200 units/month share the same "low" threshold. This is a real limitation, not a bug, and should be disclosed as HEURISTIC if a Smart Stock feature surfaces it as an insight.

Separately, `agent_core/config/monitoring_thresholds.py` defines `LOW_STOCK_COUNT_THRESHOLD=10` and `OUT_OF_STOCK_COUNT_THRESHOLD=5` — these are **counts of products**, used by `InventoryAgent._check_low_stock()` to decide whether the *aggregate* low/out-of-stock situation is bad enough to raise a MEDIUM/HIGH risk finding. This is a second, unrelated meaning of the number "5" — do not conflate the per-product unit cutoff with the count-of-products alert cutoff when documenting this to the user.

## 7. Reorder recommendations

`InventoryAgent`'s `REORDER_RECOMMENDATIONS` mode splits candidates into:
- **STRONG**: out-of-stock AND recent dispatch activity recorded (i.e., it's actually moving and is now at zero).
- **WEAK**: out-of-stock but no recent recorded dispatch activity.

This is a heuristic ranking, not a true reorder-point/lead-time/MOQ model — no supplier lead time, minimum order quantity, or cost data exists anywhere in this codebase. Label any Smart Stock reorder suggestion as HEURISTIC.

`EXCESS_STOCK` uses a separate heuristic: `current_stock >= 50 AND zero recorded dispatches` (from `agent_core/config/monitoring_thresholds.py::EXCESS_STOCK_MIN_UNITS=50.0`) — again a fixed unit count, not velocity-normalized, since dispatch data per-row is unreliable (§3).

## 8. Data freshness

**Correction (verified during Phase 1 implementation):** `agent_core/agents/_shared_inventory_data.py::stock_sqlite_freshness_warning()` does **not** check the live stock Excel workbook at all — its own code checks the mtime of `data/permaweld.db` (the separate, STALE SQLite database that only holds the monetary stock-VALUE figure, §9 below). The function name references "sqlite" for exactly this reason. This audit's original text incorrectly described it as checking "the stock Excel file's own mtime" — corrected here.

The practical consequence: **no freshness check of any kind exists anywhere in this codebase for the live Excel stock source** (`data/stock/*.xlsx`, matched by a glob pattern for multiple possible filenames — not even a single well-defined file to take an mtime of). `stock_sqlite_freshness_warning()` is only meaningful for, and must only be displayed alongside, the SQLite stock-value figure it actually checks — never presented as if it covers current_stock/low-stock data from the live Excel source. Any Smart Stock feature must show current-stock freshness as `DATA NOT AVAILABLE` rather than reuse this function out of context. This is a real, honest gap — not something to fabricate a new check for casually, since the underlying file set is a glob match, not one canonical path. If a freshness signal for the live stock source is wanted later, the sales-data pattern (check the data's own recency, e.g. a "last dispatch date" column) is the safer model than a file-mtime guess.

## 9. Data authority — every stock figure, one table

| Figure | Source | Authority | Notes |
|---|---|---|---|
| Current stock / balance | Excel via `utils/stock_loader.py` | **REAL** | Live, but freshness only checked by file mtime (§8) |
| Dispatch / movement | Dispatch Log sheet via `load_dispatch_df()` | **REAL** | The only reliable movement source; stock sheet's own `dispatched` column is not |
| Stock value (₹) | SQLite `stock` table via `load_stock_value_from_sqlite()` | **STALE** | Only source with a monetary figure at all; confirmed last synced 2026-05-19, ~108+ days stale as of this audit |
| Low stock / out of stock counts | `get_stock_summary()`, flat <5-unit cutoff | **REAL but HEURISTIC threshold** | Real current data, arbitrary uniform cutoff |
| `velocity_score` (Import Planning) | Legacy SQLite-derived | **HEURISTIC** (established Batch 4 — do not weaken) | Not real stock movement |
| Reorder / excess stock flags | InventoryAgent heuristics | **HEURISTIC** | No lead-time/MOQ model exists |
| Historical stock-over-time | — | **DATA NOT AVAILABLE** | No snapshot table exists anywhere |

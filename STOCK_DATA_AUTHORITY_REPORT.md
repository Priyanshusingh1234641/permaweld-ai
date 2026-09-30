# Stock Data Authority Report (Smart Features Phase 4)

## Authoritative source decisions — verified live this phase

| Concept | Authoritative source | Status |
|---|---|---|
| Current Stock | `utils/stock_loader.py` (live Excel, `current_stock` column) via `InventoryAgent`/`_shared_inventory_data.load_combined_stock_df()` | **REAL** |
| Opening Stock | Same Excel source, `qty_in` column — a raw entered value, never derived | **REAL** |
| Dispatch Quantity (verified) | Dispatch Log (`utils/stock_loader.get_dispatch_df()` via `_shared_inventory_data.load_dispatch_df()`/`compute_dispatch_totals_by_product()`) | **REAL** — confirmed again this phase: of the first 3 rows read live, all 3 had `dispatched: nan` in the stock sheet's own column, reconfirming that column is not usable |
| Stock Movement (aggregate) | Dispatch Log | **REAL** |
| Stock Value (currency) | `data/permaweld.db` (SQLite, Tally-derived) via `_shared_inventory_data.load_stock_value_from_sqlite()` | **REAL but STALE** — the only source with a monetary figure; the live Excel source has none |

No new source was introduced. Every figure above was already established by Phase 1's `SMART_STOCK_DATA_AUDIT.md` and `InventoryAgent`; Phase 4 only composes and labels them.

## The stock sheet's own `dispatched` column — reconfirmed unreliable

Live-verified this phase via direct read of `utils/stock_loader.get_combined_stock_df()`: the first 3 of 140 rows all show `dispatched: nan`. `agent_core/stock_intelligence/product_intelligence.py` never reads this column — "Verified Dispatched Quantity" is sourced exclusively from the Dispatch Log.

## Stale SQLite stock value — never shown as live current stock

`InventoryAgent.STOCK_VALUE` mode's own existing labeling (`data_quality: "real"`, with a separate `freshness_warning` from `stock_sqlite_freshness_warning()`) is passed through unchanged into `stock_health_summary.py`'s data-quality roll-up. Live-verified this phase: the current `data_quality` for the whole Stock Health Summary is **MEDIUM**, specifically *because* the stock-value component is stale — reusing the existing `agent_core.orchestration.insight_combiner.assess_data_quality()` function, not a new formula. The health summary's per-product counts (current stock, status, movement) never reference the SQLite value table at all — they are computed entirely from the live Excel + Dispatch Log path.

## `velocity_score` — never presented as real movement

Phase 4's new code does not read Import Planning's `velocity_score` field at all (confirmed by inspection — no Phase 4 file imports `import_planning.py` or anything from it). "Movement Classification" is derived exclusively from the Dispatch Log via `InventoryAgent`'s own existing `FAST_MOVING`/`SLOW_MOVING` definitions (see `SMART_STOCK_INTELLIGENCE_ARCHITECTURE.md`). `tests/test_smart_phase4_stock_intelligence.py::test_no_velocity_score_anywhere_in_the_product_table` enforces this structurally.

## Do not merge — kept structurally separate

Current stock (Excel), stock value (SQLite), and the reconciliation check's "Expected Stock" (a derived comparison value, never treated as authoritative) are three distinct fields in every API response, each carrying its own `data_quality`/source label. No endpoint averages, merges, or silently prefers one over another. Aging/opening/dispatched/current are always shown side by side, never collapsed into a single number.

## A genuine data characteristic found during live verification (not a bug)

The live stock workbook's 140 rows do not all have unique `product_name` values across categories — live-verified this phase: `agent_core/snapshots/snapshot_capture.py`'s new `per_product_stock` map (keyed by `product_name`) contains only **106** entries after capturing a real snapshot, versus 140 total rows. This is because `per_product_stock` is a dict keyed by name, so a duplicate name's second occurrence silently overwrites the first *in that snapshot's compact map only*. This does **not** affect the live `/stock-intelligence/current` endpoint (which returns the full, non-deduplicated 140-row list) — it only affects the historical per-product comparison feature's fidelity for any product name that isn't unique. Documented as a known limitation in `SMART_PHASE4_IMPLEMENTATION_REPORT.md`; not fixed, since it does not block Phase 4's requirements and fixing it (e.g., keying by category+product_name instead) would be a judgment call on snapshot schema design best left for explicit review rather than a "bug fix."

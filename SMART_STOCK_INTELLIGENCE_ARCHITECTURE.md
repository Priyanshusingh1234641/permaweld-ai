# Smart Stock Intelligence Architecture (Smart Features Phase 4)

## Why no `InventoryAgentV2`/`StockServiceV2` was created

Every current-state calculation Phase 4 needed already existed in `InventoryAgent`: `SUMMARY` (totals/low/out-of-stock), `STOCK_VALUE` (SQLite, stale), `MOVEMENT_ANALYSIS` (Dispatch Log aggregate stats), `FAST_MOVING` (top-20 by dispatched qty), `SLOW_MOVING` (zero-dispatch products). `agent_core/stock_intelligence/stock_intelligence_service.py` dispatches `InventoryAgent` exactly as every other phase's composition layer does (`AgentDispatcher`, unmodified) — it is a **presentation/enrichment layer**, not a duplicate calculator. New code was only written for genuinely new concerns InventoryAgent doesn't cover: a per-product enriched table (InventoryAgent's modes return aggregates or top-20 lists, never a full per-product row set), a reconciliation check (didn't exist anywhere), and historical per-product comparison (didn't exist anywhere — Phase 2's snapshots only stored aggregate counts).

## Module map

| Module | Responsibility | Reuses |
|---|---|---|
| `stock_intelligence_service.py` | Orchestrates the current-state bundle | `AgentDispatcher`, `InventoryAgent` |
| `stock_status.py` | Per-product HEALTHY/LOW STOCK/CRITICAL STOCK classification | `utils/stock_loader.py`'s existing `<5` heuristic (unchanged, relabeled) |
| `product_intelligence.py` | Per-product table: current/opening/dispatched/status/movement | `_shared_inventory_data.load_combined_stock_df()`, `compute_dispatch_totals_by_product()` |
| `stock_reconciliation.py` | Expected vs. Actual check | Same per-product fields already loaded — no new source |
| `stock_alerts.py` | Read-only alerts | `InventoryAgent.findings`, `INVENTORY_RISK_COUNT_THRESHOLD`, this package's own reconciliation |
| `stock_health_summary.py` | Aggregate counts + data-quality rollup | `insight_combiner.assess_data_quality()` (Phase 5, reused verbatim) |
| `stock_comparison.py` | Historical comparison | Phase 2's `build_daily_comparison()`, unmodified, plus a new per-product diff |

## Feature 1 — Smart Current Stock

Per product: `current_stock`, `opening_stock` (`qty_in`), `verified_dispatched_qty` (Dispatch Log only — never the stock sheet's own ~99%-empty `dispatched` column, reconfirmed live this phase), `stock_status`, `data_source` per field. **Stock status thresholds are not new**: `HEALTHY`/`LOW STOCK`/`CRITICAL STOCK` map 1:1 onto `utils/stock_loader.get_stock_summary()`'s existing `<5`/`<=0` cutoffs — verified live and by unit test (`test_stock_status_counts_match_get_stock_summary_exactly`) that the per-product breakdown's counts equal the existing aggregate `low_stock`/`out_of_stock` fields exactly. This cutoff is explicitly labeled **HEURISTIC** (a uniform rule applied identically to every product, not a tuned per-product business rule) everywhere it's surfaced — never presented as an official business threshold.

## Feature 2 — Real Stock Movement Intelligence

**DATA THRESHOLD DECISION REQUIRED, disclosed rather than silently invented:** only two movement rules exist anywhere in this codebase, both already defined by `InventoryAgent`:
- **NO RECENT MOVEMENT** = zero dispatch activity in the Dispatch Log (relabeled from `InventoryAgent`'s own `SLOW_MOVING` mode, which is what that mode actually measures — "slow" was a misnomer for "zero," corrected here in presentation only, not in `InventoryAgent` itself).
- **FAST MOVING** = the existing top-20-by-dispatched-quantity rank `InventoryAgent.FAST_MOVING` already returns — a rank cutoff, not a magnitude threshold.
- Every other product with *some* recorded dispatch activity is labeled **NORMAL**.

A distinct graduated **SLOW MOVING** tier (some movement, but less than a cutoff) does **not** correspond to any existing deterministic rule in this codebase. Rather than invent a percentile or magnitude threshold to populate it, Phase 4 does not produce that tier — this is a deliberate, documented gap, not an oversight. `velocity_score` (Import Planning) is never read by any Phase 4 module.

## Feature 3 — Smart Stock Alerts

See `OUTSTANDING_ALERT_RULES.md`'s sibling reasoning, applied to stock: `out_of_stock_high`/`low_stock_elevated` republish `InventoryAgent`'s own existing findings verbatim; `no_recent_movement_elevated` reuses the existing `INVENTORY_RISK_COUNT_THRESHOLD` (10) constant (originally scoped for a stricter excess-stock definition, reused here for a broader "no dispatch activity" count — the underlying policy question, "how many affected products before this matters," is identical); `stock_data_discrepancy` comes from this package's own reconciliation check, never a second source fetched solely to manufacture a warning.

## Feature 4 — Stock Health Summary

All counts are plain aggregations of the per-product table. `data_quality` (HIGH/MEDIUM/LOW) reuses `agent_core.orchestration.insight_combiner.assess_data_quality()` unmodified — live-verified this phase to correctly return `MEDIUM` (not a false `HIGH`) because the stock-value component is stale, even though current-stock and movement are both real.

## Feature 5 — Stock Reconciliation

See `STOCK_RECONCILIATION_RULES.md` for the full rule set. Never used to derive or correct `current_stock` — a check only.

## Feature 6 — Historical Stock Intelligence

**Audit performed before writing this feature** (see `agent_core/stock_intelligence/stock_comparison.py`'s own module docstring for the full 4-question audit): current stock is authoritative (yes); snapshots can be captured safely (yes, read-only); comparisons are meaningful for both the existing aggregate counts and a new per-product figure (yes, with a disclosed caveat about workbook update frequency); this is not guaranteed to avoid misleading trends if the source file itself is updated infrequently (disclosed, not solved).

**Decision: safe to add, additively.** `agent_core/snapshots/snapshot_capture.py`'s existing `_inventory_section()` (a Phase 2 file) was extended — not rewritten — with one new optional field, `per_product_stock` (a compact `{product_name: current_stock}` map, not a raw Excel dump). This is additive: existing fields (`total_products`/`low_stock`/`out_of_stock`) are unchanged, storage format and idempotency behavior are unchanged, and a snapshot captured before this change simply lacks the field — handled explicitly as `DATA_NOT_AVAILABLE` by `stock_comparison.py`, never assumed to be zero. All pre-existing Phase 2/3 snapshot tests pass unmodified except one, which was updated to allow (and validate the shape of) this one new field — see `SMART_PHASE4_TEST_REPORT.md`.

Aggregate `low_stock`/`out_of_stock` comparison is reused **unmodified** from Phase 2's `build_daily_comparison()` — `stock_comparison.py` never recomputes it. Per-product `products_increased`/`products_decreased`/`major_changes` (top 10 by absolute change) is new, computed only when both compared snapshots carry `per_product_stock`.

## Role security

`md`/`desk4` on both `/stock-intelligence/current` and `/stock-intelligence/comparison` — mirrors `InventoryAgent`'s own registered permission (`agent_core/integrations/registration.py`) and the existing Stock Overview/Stock Movement pages' `STOCK_ROLES` gate exactly. No new permission was invented.

## Automation safety

No file in `agent_core/stock_intelligence/` imports anything from `notifications`, `gmail`, `tally`, the stock-write endpoint (`POST /api/stock/dispatch`), the Approval Engine, or the Safe Action Framework — confirmed by direct inspection. Every endpoint is a `GET`; nothing here can modify stock, Tally, or create a purchase/dispatch record.

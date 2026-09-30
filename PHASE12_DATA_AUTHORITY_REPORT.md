# Phase 12 — Data Authority Report

Confirms every Phase 12 feature respects the project's standing data authority rules. Each rule below was independently re-verified against current source this session, not assumed from prior phase reports.

## Outstanding

**Rule**: OutstandingAgent's `calculate_outstanding_analysis()` pipeline is the sole authoritative source. Never the Forecasting SQLite outstanding table, never Predictions Cash Flow, never Working Capital.

**Verified this phase**:
- `fastapi_service/routers/client.py`'s outstanding lookup (now exact-matched) reads `utils/outstanding_loader.load_outstanding()`'s `sheet1` — the same real per-invoice source OutstandingAgent itself uses — not the SQLite table. No change to which source is read, only to how a customer name is matched against it.
- The new recommendation feed's per-customer items (`build_recommendation_feed()`) read `outstanding.data.collection_priority`, which is `OutstandingAgent`'s own already-existing `_collection_priority()` output — not a new query, not a new source.
- The new "who should I follow up with" / "why" voice intents read `data.customers` from the existing `/outstanding` (OutstandingIntelligenceCurrent) response — the same authoritative pipeline the Outstanding page itself renders.
- No Phase 12 code anywhere imports or reads `data/permaweld.db`, `smart_accounts`'s SQLite-backed functions, or any Forecasting/Predictions/Working-Capital module.

## Stock

**Rule**: current-stock quantity is REAL, from the live Excel source. Stock VALUE (currency) is a separate, potentially STALE SQLite-backed figure. Never combine or present one as the other.

**Verified this phase**:
- `agent_core/stock_intelligence/dispatch_trends.py` reads only `utils/stock_loader.get_dispatch_df()` — real dispatch quantities — never touches the SQLite stock-value table. Confirmed by an explicit regression test (`test_never_imports_from_import_planning`) that the module has zero import of `import_planning` (the module that owns the stale SQLite-based `velocity_score` heuristic).
- The wired-in reorder recommendations (`InventoryAgent._reorder_recommendations()`) operate on `current_stock` (real) and dispatch totals (real) only — no value figure involved.
- The new "fast-moving products" / "no recent movement" voice queries read `movement_classification` per product from the existing `/stock-intelligence` response — the same field the Products tab already renders, itself derived from real quantity/dispatch data only.
- No new code path anywhere in Phase 12 reads or displays stock VALUE.

## Sales

**Rule**: use actual sales register data. Do not invent targets, salesperson attribution, or lost-customer determinations unless real data supports them.

**Verified this phase**:
- `_product_trends()` (new `SalesIntelligenceAgent` capability) reads only `utils/sales_loader.py`'s real, multi-year sales register via the agent's existing `_load_data()`/`_revenue_col()` helpers — no new data source.
- **No sales target is created, stored, read, or displayed anywhere in Phase 12.** Confirmed by grep: no new code references a target/goal figure.
- **No salesperson attribution is added.** The `salesperson` field remains untouched and unused (confirmed still empty in the real register, per Phase 11's finding, re-confirmed unchanged this phase).
- The still-accumulating-year exclusion (`PRODUCT_TREND_MIN_YEAR_COMPLETENESS_RATIO`) is an objective check on real transaction counts already present in the data — it does not invent a fiscal-year-end date or any external calendar fact. Verified live: the real current year (2026-27, 159 records) is correctly excluded from the trend comparison, leaving 2024-25 vs 2025-26 (both complete, 751-761 records) as the real comparison baseline.

## Customers

**Rule**: do not expand risky customer matching. No canonical customer identity exists.

**Verified this phase**:
- The customer-matching fix (`_exact_match()`) is a **narrowing** change — it can only reduce matches (removing false positives), never add a new customer-linking capability. Confirmed by test and live verification: `client_profile()` now returns single-entity data only.
- No Phase 12 feature merges data across sales/outstanding/tender/billing by name. The Customer Lookup page's scope is unchanged (still 4 sources, still md-only, still the one page this logic serves).
- Quotation history and visit history integration into the customer profile — both considered during Phase 11 — were **not built** this phase, specifically because they would require the same identity-matching decision that remains unresolved. See `PHASE12_CUSTOMER_MATCHING_REVIEW.md` for the full reasoning.

## Snapshots

**Rule**: historical intelligence (yesterday, growth, decline) must use genuine captured snapshots — never fabricate a comparison when none exists.

**Verified this phase**:
- The Top 5 Business Risks extension does not touch snapshot comparison at all — it only widens an existing real-time alert slice from 3 to 5 items, with no dependency on historical data.
- No Phase 12 feature invents a "since yesterday" or "growth" figure. The Product Sales Trends and Dispatch Consumption Trends features both compare real historical WINDOWS (fiscal years / dispatch-log date range) using data that genuinely exists — not a fabricated day-over-day snapshot comparison, and both explicitly disclose their comparison window (`compared_years`, `coverage_note`) rather than implying "as of today."

## Cross-cutting confirmation

- No Phase 12 code merges the authoritative OutstandingAgent figure with any other outstanding source.
- No Phase 12 code presents stock quantity and stock value as the same concept.
- No Phase 12 code fabricates a sales target, a customer risk score, or a business anomaly without a real historical baseline.
- Every new "trend" classification (dispatch, product sales) discloses its exact classification rule and comparison window in its own API response (`trend_classification_rule`, `coverage_note`) — never presented as an unqualified fact.

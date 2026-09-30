# Smart Features Phase 8 — Data Authority Report

## Outstanding

Unchanged: OutstandingAgent (`agent_core/outstanding_intelligence/outstanding_intelligence_service.py`) remains the sole authoritative source, reached via the same `getOutstandingIntelligence()`/`getDailySummary()` functions Phase 3/1 already established. The authoritative figure used in this session's test fixtures is ₹17,534,732.53 (`₹1.75Cr` compact), matching the spec's own expected value — never hardcoded into production code, only used as a realistic test fixture value exactly as Phase 7 already did.

The known non-authoritative Forecasting SQLite figure (~₹2.45 crore) is **never fetched, referenced, merged, or displayed anywhere in Phase 8's code**. Confirmed by:

- `tests/command-center-page.test.tsx::"renders the real authoritative total outstanding figure"` — asserts the rendered page never contains "2.45".
- `tests/alert-center.test.ts::discrepancyAlertsToUnified` — asserts the rendered discrepancy alert text never contains "2.45 crore" or the word "sqlite" (unchanged from Phase 7, re-verified this phase).
- No new code path added this phase calls `forecasting_agent` or reads `data/permaweld.db`'s SQLite `outstanding` table.

## Discrepancy handling — unchanged from Phase 7

The Data Authority Rule's instruction — "Do not fetch that source unless an already-existing legitimate workflow requires it. If an existing discrepancy workflow surfaces it: Show an explicit warning" — continues to be satisfied exactly as Phase 7 established: `discrepancyAlertsToUnified()` reuses the existing `hasDataSourceDiscrepancy()` check against already-fetched `ApprovalRecord`s; Phase 8 adds nothing new here and does not call `POST /agent-core-test/workflow/test` (the only endpoint that would actually dispatch `forecasting_agent`).

## Stock

Unchanged: `health_summary` (live current-stock quantity) and `stock_value_sqlite_freshness_warning` (the separate, potentially-stale SQLite stock *value*) remain distinct, never merged, never presented at the same freshness level. The Command Center's Data Quality Summary card (new this phase) reads `s.stock.data.summary?.data_quality === "real"` — a direct read of the existing field, not a new computation — and separately, unconditionally, still shows the `SourceBadge kind="STALE"` row when the freshness warning is present.

## Quotation

Unchanged: `quote_log.json` (via `fastapi_service/routers/quotation.py`) remains the sole source for `total_quotations`/`possible_duplicates`. Nothing in Phase 8 reads or writes quotation data differently.

## Sales — the one genuinely new source this phase

`SalesIntelligenceAgent`'s real findings and real `freshness_warning` (see `SALES_ALERT_RULES.md`) are now surfaced as alerts and in the Command Center's Sales Attention Summary. This is presented with the SAME data-quality discipline as every other category: `data_authority_note` and the `SourceBadge`/`DataQualityBadge` treatment are read directly from the existing response fields, never a new quality score. Sales alerts are labeled `dataFreshness: "real"` because they are read directly from the live 5-fiscal-year sales register with no modeling applied.

## Legacy `/alerts` endpoint — now role-filtered, still not authoritative

Fixing the legacy endpoint's role gate (Part 1) is a **security** fix, not a data-authority reclassification: its underlying computation still reads raw dataframes directly (not OutstandingAgent/Smart Stock Intelligence), so it remains a separate, non-authoritative path — now correctly restricted to the roles who already had a reason to see each domain, but still not the source of truth the Alert Center / Command Center use. The two systems were not merged or reconciled this phase (see `PHASE8_KNOWN_LIMITATIONS.md`).

## Summary: nothing new was calculated as a financial figure

Every number surfaced by Phase 8's new code is either (a) read verbatim from an existing authoritative field (sales findings/freshness, outstanding/stock/quotation data-quality flags, automation health), or (b) a fixed, disclosed UI-priority label carrying no financial meaning (sales-finding fallback severity, freshness-alert severity) — documented in `SALES_ALERT_RULES.md` and `SMART_ALERT_CENTER_RULES.md`. No new backend calculation, threshold, or agent was added.

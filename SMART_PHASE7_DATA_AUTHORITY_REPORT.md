# Smart Features Phase 7 — Data Authority Report

## Outstanding

Authoritative source: OutstandingAgent (`agent_core/outstanding_intelligence/outstanding_intelligence_service.py`), reached via `getOutstandingIntelligence()` (`["outstanding-intelligence"]`) and `getDailySummary()` (`["daily-summary"]`, `outstanding.data.total_outstanding`) — the same two functions Phases 1 and 3 already use, called with no modification.

Both the Command Center and the Alert Center read `total_outstanding.total_outstanding` only when `data_quality === "real"` (the Command Center's `MetricCard` shows `formatCompactInr(s.outstanding.data.total_outstanding?.total_outstanding)`, which is `undefined`/"Data Not Available" whenever that field is absent — never a fallback figure). The known non-authoritative Forecasting SQLite figure (~₹2.45 crore) is **never fetched, referenced, or displayed anywhere in Phase 7's code** — confirmed by `tests/alert-center.test.ts::discrepancyAlertsToUnified` asserting the rendered discrepancy alert never contains "2.45 crore" or the word "sqlite", and `tests/command-center-page.test.tsx` asserting the rendered command-center page never shows that figure either.

## Stock

Authoritative source: Smart Stock Intelligence (`agent_core/stock_intelligence/stock_intelligence_service.py`), via `getStockIntelligence()` — same function, same `["stock-intelligence"]` key as `/stock-intelligence`'s own page. The live-current-stock vs. stale-SQLite-value distinction (confirmed real in code during the audit — `stock_value_sqlite_freshness_warning` is a separate field from `health_summary`) is preserved verbatim: the Command Center shows `s.stock.stock_value_sqlite_freshness_warning` as a distinct `SourceBadge kind="STALE"` row, never merged into or presented at the same freshness level as the live `health_summary` counts (which get `SourceBadge kind="REAL"`).

## Quotation

Authoritative source: Smart Quotation Intelligence (`fastapi_service/routers/quotation.py`), via `getQuotationIntelligenceSummary()` — same function, same `["quotation-intelligence-summary"]` key as the Quotations page's own Smart Quotation Intelligence tab. `possible_duplicates.count`/`.groups` are read verbatim; `draft_quotations` (confirmed genuinely `DATA_NOT_AVAILABLE` in the backend) is never spoken or displayed as a real number anywhere in Phase 7. No discount logic, draft count, or duplicate-count formula is invented — the Alert Center's fixed `MEDIUM` severity for duplicate groups is a UI-priority label, not a business calculation (see `SMART_ALERT_CENTER_RULES.md`).

## Daily Business Intelligence / Historical Snapshots

Reuses `getDailySummary()` and `getDailyComparison()` verbatim — the Command Center composes their already-computed output, it does not recompute `briefing.sections` or the day-over-day comparison. The zero/one/two-snapshot distinction is the backend's own (`build_daily_comparison()`'s explicit branches, confirmed in the Phase 7 audit) — the frontend simply displays `comparison.data.reason` rather than re-deriving its own message.

## Agent Core health / Automation status

Reuses `getAutomationStatus()` verbatim (`["automation-status"]`, same key `/automation`'s own page uses). `recent_failures[].recoverable` (a real backend field) drives the Alert Center's automation severity mapping — never an invented "how bad is this failure" score.

## Data-source discrepancy

Reuses the **existing** `hasDataSourceDiscrepancy()` check (`components/shared/discrepancy-warning.tsx`, unchanged since Phase 6/Insights) against `ApprovalRecord.context.reason` — the same check `/insights` already performs. Phase 7 does **not** add a new discrepancy-detection mechanism, and does **not** call `POST /agent-core-test/workflow/test` (the only endpoint that would actually dispatch `forecasting_agent` alongside `outstanding_agent` to produce a fresh discrepancy signal) — doing so proactively would violate Part 5's explicit "do NOT fetch extra sources simply to manufacture warnings" instruction. A discrepancy is only ever surfaced in the Command Center / Alert Center when it *already* exists in the Approval Engine's own already-fetched records, exactly as `/insights` already shows it.

## Sales

Reuses `getDailySummary()`'s `sales.most_recent_day` (Sales Intelligence Agent, confirmed real and distinct from raw sales CRUD in the audit) — no separate Sales Intelligence endpoint was added or needed; Phase 7 does not introduce a standalone Sales section beyond what Phase 1's daily summary already computes, since no additional real sales-intelligence endpoint exists to compose.

## Summary: nothing new was calculated

Every number shown anywhere in `/command-center` or `/alert-center` is either (a) read verbatim from an existing authoritative API field, or (b) a fixed, disclosed UI-priority label (quotation-duplicate severity, circuit-breaker-state severity, recommended-action copy) that carries no financial meaning of its own. No new backend endpoint, no new agent, and no new calculation was added in this phase.

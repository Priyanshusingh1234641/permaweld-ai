# MD Daily Command Center — Architecture

`next-app/app/(dashboard)/command-center/page.tsx` (route `/command-center`, md-only — `RequireRole(["md"])`, mirroring `/agent-core-test/daily-summary`'s own md-only gate, which this page is built on).

## Decision: composition, not a new backend endpoint

Every section below already has a real, authoritative, already-role-gated source. Rather than adding a new FastAPI "mega-endpoint" that would re-call the same underlying agents a second time (or worse, re-implement their composition), the Command Center is a pure `next-app` composition of six already-existing queries, each using the **identical TanStack Query key** its own dedicated page/hook already uses:

| Section | Query key | Source function |
|---|---|---|
| Business/Sales/Outstanding/Stock summary | `["daily-summary"]` | `getDailySummary` (Phase 1) |
| Outstanding alerts (attention panel) | `["outstanding-intelligence"]` | `getOutstandingIntelligence` (Phase 3) |
| Stock alerts (attention panel) | `["stock-intelligence"]` | `getStockIntelligence` (Phase 4) |
| Quotation summary + duplicate alerts | `["quotation-intelligence-summary"]` | `getQuotationIntelligenceSummary` (Phase 5) |
| Agent Core monitoring (attention panel) | `["automation-status"]` | `getAutomationStatus` (Phase 7 audit — pre-existing) |
| Data-source discrepancy flags | `["approvals","all"]` | `listApprovals` (Phase 6-era Approval Engine) |
| Historical comparison | `["daily-comparison"]` | `getDailyComparison` (Phase 2) |

Because every key matches, navigating from the Command Center to any of the individual dedicated pages (`/outstanding`, `/stock-intelligence`, `/quotations`, `/automation`, `/approvals`, `/historical-intelligence`) reuses the same warm cache rather than re-fetching — the same pattern Phase 6's voice queries already established.

Each section fetches and renders **independently**: `summary` (daily-summary) is the only hard gate (a loading/error state blocks the whole page, since every KPI card depends on it); the other five degrade individually — if e.g. Automation Status fails, the Management Attention Panel simply omits automation-category alerts rather than failing the whole page, and nothing is ever silently fabricated in its place.

## The 8 sections (Part 4)

1. **Business Summary** — the page header + generated-at timestamp + `data_authority_note`.
2. **Sales Summary** — `s.sales.most_recent_day` (Today's/Most Recent Sales metric card).
3. **Outstanding Summary** — `s.outstanding.data.total_outstanding` (Total Outstanding metric card).
4. **Stock Summary** — `s.stock.data.summary` (Low Stock / Out of Stock metric cards) + the live-vs-stale SQLite value warning.
5. **Quotation Summary** — `quotation.data.total_quotations` + duplicate-count hint — genuinely new; not present on the existing `/dashboard` or `DailyBusinessIntelligenceCard`.
6. **Critical Attention Required** — the Management Attention Panel (see §Management Attention Panel).
7. **Data Quality / Freshness** — the `SourceBadge` row (REAL for live counts, STALE when `stock_value_sqlite_freshness_warning` is present) plus `data_authority_note`.
8. **Historical Changes** — the "What Changed Since Last Snapshot" card, reusing `getDailyComparison` and the shared `MetricComparisonTile` component verbatim.

## Management Attention Panel

Reuses `lib/domain/alert-center.ts::buildUnifiedAlerts()` — the exact same function and the exact same `<AlertList>` component the dedicated Alert Center page (`/alert-center`) uses — with every category included (the Command Center is md-only, and every category's own backend gate already permits md). See `SMART_ALERT_CENTER_RULES.md` for severity/priority rules; this page never invents a second priority scheme.

## What Changed panel

Renders `comparison.data.reason` verbatim on `DATA_NOT_AVAILABLE` — this single string already distinguishes "No daily snapshot has been captured yet." (zero snapshots) from "Only one snapshot exists — a historical comparison requires at least two." (exactly one snapshot), per `agent_core/snapshots/snapshot_comparison.py::build_daily_comparison()`'s own explicit branches. No new zero/one/two-snapshot UI logic was written — the existing backend distinction is simply displayed honestly.

## Never says "everything is good" without support

The Management Attention Panel's empty state ("No alerts right now — every source this center reads from is currently reporting no active alert") only renders when `buildUnifiedAlerts()` genuinely returns zero items across every category the current fetch succeeded on — never a static/default string.

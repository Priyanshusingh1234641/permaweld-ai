# Historical Intelligence Report (Smart Features Phase 2)

## What was built

A dedicated, read-only page at `/historical-intelligence` (nav: Intelligence group, `next-app/components/layout/nav-config.ts`), gated by `INTELLIGENCE_ROLES` (md-only — the identical role set already used by Daily Intelligence, Forecasting, Predictions, and Analytics; no new permission was invented).

The page shows, in order:
1. **A snapshot count** and a manual **"Capture Today's Snapshot"** button (md-only by virtue of the page's own role gate). This is a plain data-recording action — see Automation Safety below.
2. **Change Since Previous Snapshot** — the same 4 comparison tiles (Outstanding, Sales, Low Stock, Out of Stock) shown on the main dashboard, reusing the identical `MetricComparisonTile` component and `useDailyComparison()` hook, with the comparison date shown via `formatLongDate` (e.g. "01 September 2026").
3. **Outstanding History** — a line chart (`OutstandingHistoryChart`) plotting only snapshots whose outstanding figure has `data_quality: "real"`. If fewer than 2 real points exist, no chart is drawn — an honest empty state is shown instead ("Historical trend will become available after more daily snapshots.").
4. **Snapshot Log** — a full table of every stored snapshot (date, outstanding, most recent sales day + revenue, low/out-of-stock counts, captured-at timestamp), via the existing shared `DataTable` component.

## No fake historical charts

`OutstandingHistoryChart`'s own filter (`data_quality === "real"` and `typeof total_outstanding === "number"`) means a snapshot whose outstanding capture failed on a given day is simply excluded from the line — never interpolated, never assumed, never silently treated as "same as yesterday." The `< 2 points` guard mirrors the exact same pattern the pre-existing `RevenueTrendChart` (dashboard) already uses for its own "not enough history yet" case — this is a reused convention, not a new one invented for this page.

## First-snapshot / empty-state behavior

Live-verified this phase: with zero snapshots, the page renders `EmptyState` with the exact required copy — *"Historical trend will become available after more daily snapshots."* — both at the page level (no snapshots at all) and inside `OutstandingHistoryChart` (fewer than 2 real points). With exactly one snapshot, the Change Since Previous Snapshot card shows the comparison API's own honest reason string ("Only one snapshot exists — a historical comparison requires at least two.") rather than a fabricated zero.

## Manual capture button — a deliberate, scoped addition

Neither the dashboard integration spec nor the historical-page spec explicitly requested a manual capture control, but without one, snapshots would only ever be created by the isolated 7 AM scheduler (see `SMART_PHASE2_IMPLEMENTATION_REPORT.md`'s Scheduler Decision section) — making same-day testing, demoing, or recovering from a missed scheduled run impossible without direct API access. The button:
- Is visible only to `md` (the page's own role gate).
- Performs the identical action the scheduler performs — a call to `POST /api/daily-snapshot/capture` — nothing new or riskier.
- Never sends a message, modifies a business record, or executes a payment (see Automation Safety below).

## Automation safety

Every write this feature can perform — scheduled or manual — is exactly one thing: an upsert into `agent_core`'s own isolated `daily_snapshots.json` file. Verified by code inspection of `agent_core/snapshots/snapshot_capture.py` and `daily_snapshot_store.py`: neither module imports anything from `notifications`, `gmail`, `tally`, `invoices`, `accounts`-write paths, or any messaging/payment-capable module. No financial action, message, or business-record modification is reachable from this feature.

## Known limitations

- The history is only as deep as the number of days this system has been running — no backfill of past dates was performed or is possible (there is no historical source to backfill from; this was the entire premise of Phase 1's "changes since yesterday: DATA NOT AVAILABLE" finding).
- The Outstanding History chart shows only the authoritative outstanding total over time — it deliberately does not plot the non-authoritative SQLite figure, the billing-register figures, or any `BusinessMonitoringAgent`-derived figure, consistent with the Data Authority Rule (`DAILY_SNAPSHOT_DATA_MODEL.md`).
- Sales history in the Snapshot Log shows the *most recent recorded sales day* captured at snapshot time, not literally "that day's total" if the sales register has gaps — see `DAILY_SNAPSHOT_DATA_MODEL.md` and the sales-comparison guard in `SMART_PHASE2_IMPLEMENTATION_REPORT.md` for the full reasoning.

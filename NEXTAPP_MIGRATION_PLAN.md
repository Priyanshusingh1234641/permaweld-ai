# NEXTAPP_MIGRATION_PLAN.md

Goal, as directed: `localhost:3000` becomes the one complete Permaweld
application. `web/` (5173) stays untouched, used only as a live reference
and fallback until every feature below is migrated, connected to real
data, and tested. Every API reused as-is from Express/FastAPI — no backend
logic duplicated. No page ships until it's wired to the real endpoint it
already has in `web/`; nothing gets a "Soon" badge once real data is
behind it.

This plan does not implement anything yet — per your instruction, it waits
for your review first.

## Adjusted target structure

Your requested tree, adjusted only where `FULL_MIGRATION_AUDIT.md` found a
named item doesn't exist or an existing page was left out. Additions are
marked **[NEW HOME]**; unresolved naming conflicts are marked **[DECIDE]**.

```
localhost:3000
├── Premium Dashboard                          (exists — will absorb more KPIs)
├── Sales
│   ├── Dashboard                              (Sales.tsx)
│   ├── Quotations                             (Quotation.tsx)
│   ├── Invoices                               (Invoices.tsx)
│   ├── Customers                              [DECIDE: only ClientProfile.tsx exists — single lookup, not a list/CRUD]
│   └── Visits                                 (VisitTracker.tsx)
├── Tender                                     [NEW HOME — not in your original tree; desk2's entire domain, 5 tabs]
├── Accounts
│   ├── P&L / Cash Flow / GST / Working Capital / Salary / CA Chat   (Accounts.tsx, all 6 tabs)
│   └── Outstanding                            [NEW HOME — real API exists, no current page tab renders it standalone; will apply Data Authority discrepancy rule from Phase 8]
├── Inventory
│   ├── Stock Overview                         (StockIntelligence.tsx)
│   ├── Stock Movement                         [NEW HOME — real API (/api/stock/dispatch-log) exists, no current page]
│   ├── Reconciliation                         [DECIDE: no backend, no page — this would be new capability, not a migration]
│   └── Import Planning                        (ImportPlanning.tsx)
├── Tally
│   ├── Live Tally                             (Tally.tsx, 7 tabs)
│   ├── Sync                                   (LiveSync.tsx)
│   └── Tally Reports                          [DECIDE: no distinct feature exists — reuse Tally's own Analytics tab, or skip]
├── Data Entry                                 [NEW HOME — not in your original tree; every desk's daily entry point]
├── AI Center
│   ├── AI Command Center                      (exists — Agent Core registry/health, unrelated to legacy CommandCenter.tsx)
│   ├── Daily Briefing & Dollar Intelligence    [renamed from legacy "AI Command Center" — CommandCenter.tsx — to avoid the name collision above]
│   ├── Financial Analysis                     [DECIDE: closest existing thing is Accounts' P&L tab or the already-integrated FinancialAgent card]
│   ├── Forecasting                            (Forecasting.tsx — the real business-logic forecast, distinct from ForecastingAgent)
│   ├── RAG Search                             (GlobalSearch.tsx)
│   ├── Predictions                            [NEW HOME — Tender Win / Cash Flow / Pricing AI predictions, not in your tree]
│   ├── Analytics                              [NEW HOME — Year Comparison / Growth / Seasonal, not in your tree]
│   ├── Quarter Validation                     [NEW HOME — not in your tree]
│   └── Reports                                (Reports.tsx)
├── Automation Center                          (exists, unchanged)
├── Approval Center                            (exists, unchanged)
├── Insights Center                            (exists, unchanged)
├── Presentation Maker                         [NEW HOME — not in your tree]
├── Doc Reader                                 [NEW HOME — not in your tree]
├── Gmail                                      [NEW HOME — not in your tree]
└── Admin
    ├── Users                                  (Admin.tsx's Users tab, incl. login history + backup)
    ├── Roles                                  [DECIDE: role is a fixed dropdown today, not a manageable entity — either a placeholder settings sub-section or skip]
    └── Settings                               (Settings.tsx)
```

**I need your decision on the `[DECIDE]` items before or during
implementation** — not as a blocking question now, but flagged so you can
tell me per-item as we reach them (e.g. "Customers: just rename
ClientProfile for now" or "Reconciliation: skip, it never existed").
Everything else in this tree is real and has a clear source page.

## Shared foundations (build once, before any page)

1. `DataTable` component (generic row/column table with search).
2. `AgentChat` component (message list + input, used by CA Chat / Tally AI
   Chat / RAG Search).
3. `ClientCombobox`, `GstBreakdown`, `useDataEntryMeta`, `useDuplicateCheck`
   — direct ports, same API contracts.
4. Extend `MetricCard` with the variant-color + delta-indicator options
   the legacy version has.
5. A chart color/theme helper so ~12 more Recharts instances stay visually
   consistent with the existing revenue-trend chart's token-based colors
   (Part 2 design system) instead of each hardcoding hex values.

## Proposed batches (sequential, each independently usable and testable)

**Batch 1 — Sales domain**: Sales dashboard, Quotations, Invoices, Visits,
Customers (pending your Customers decision). Highest business value,
moderate complexity (PDF generation in Quotations is the one tricky part).

**Batch 2 — Accounts domain**: all 6 Accounts tabs + the new standalone
Outstanding page (with Data Authority discrepancy handling carried over
from Phase 8's pattern).

**Batch 3 — Inventory domain**: Stock Overview, Import Planning, new Stock
Movement page. Reconciliation deferred pending your decision.

**Batch 4 — Data Entry**: all 4 per-role tab sets + duplicate-check +
view-entries. Needs the shared foundations from step 1-3 above first
(`ClientCombobox`, `useDataEntryMeta`, `useDuplicateCheck`).

**Batch 5 — Tender domain**: the 5-tab Tender page (biggest single page in
the app) — New Tender / Saved / Awarded / Data / Overview.

**Batch 6 — Tally domain**: Live Tally (7 tabs), Tally Connect, Sync.
Cannot be end-to-end verified against a real Tally instance in this
environment (unchanged limitation since Phase 1) — will be built and
tested against the "not connected" empty states, which are themselves
real, correct behavior.

**Batch 7 — AI Center**: Daily Briefing/Dollar Intelligence (renamed),
Forecasting, RAG Search, Predictions, Analytics, Quarter Validation
(Reports already covered if not done in an earlier batch).

**Batch 8 — Presentation Maker, Doc Reader, Gmail**: lower business-
criticality, higher individual complexity (PPTX generation, file upload,
OAuth respectively) — last on purpose.

**Batch 9 — Admin domain**: Users (with password reset — will reuse the
exact same authenticated-mutation pattern already proven safe in
`next-app`'s Approval/Kill-Switch actions, i.e. confirmation dialogs
before any destructive/credential action), Settings, and a decision on
Roles.

Each batch, when implemented, will be: built against the real API (no
placeholder data), tested live against the running backend, and only then
have its "Soon" badge removed from the sidebar. `web/` keeps working
throughout — nothing in this plan touches it.

## What this plan deliberately does not do yet

It does not write any `next-app/` code. It does not remove any "Soon"
badge. It does not touch `web/`. It exists so you can correct the
structure, resolve the `[DECIDE]` items, and re-order or drop batches
before real implementation work starts.

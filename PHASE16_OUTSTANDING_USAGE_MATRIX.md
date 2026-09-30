# Phase 16, Part 2 — Outstanding Data Usage Matrix

Every location in `next-app` displaying Total Outstanding, outstanding risk, or a collection amount, found via `grep -rl "total_outstanding\|Total Outstanding"` across `app/`, `components/`, `hooks/`, `lib/`, then traced to its real backend source. **AUTHORITATIVE** = ultimately calls `smart_accounts.calculate_outstanding_analysis()` (directly, or via `OutstandingAgent`). **NON-AUTHORITATIVE (legitimate)** = a different real source used deliberately for a different purpose, already documented as such in-code. **NON-AUTHORITATIVE (bug)** = was accidentally not authoritative; see Part 1.

| Location | Label shown | Backend chain | Classification |
|---|---|---|---|
| `app/(dashboard)/dashboard/page.tsx` (Main Dashboard headline) | "Total Outstanding" | `/api/overview` → `overview.py::_compute_kpis` | **Was NON-AUTHORITATIVE (bug)** — **FIXED this phase**, now AUTHORITATIVE |
| `app/(dashboard)/command-center/page.tsx` | "Total Outstanding" | `/api/outstanding-intelligence/current` → `OutstandingAgent` | AUTHORITATIVE |
| `app/(dashboard)/outstanding/page.tsx` (headline) | "Total Outstanding" | `/api/accounts/outstanding` → `calculate_outstanding_analysis()` directly | AUTHORITATIVE |
| `app/(dashboard)/outstanding/page.tsx` (Daily Status, Alerts, Customer Intelligence sections) | n/a (derived) | `/api/outstanding-intelligence/current` → `OutstandingAgent` | AUTHORITATIVE |
| `components/outstanding/customer-intelligence-table.tsx` | per-customer amounts | Props from `/outstanding` page's `useOutstandingIntelligence()` — no query of its own | AUTHORITATIVE (inherited) |
| `components/dashboard/daily-business-intelligence.tsx` (Main Dashboard's own "Good Morning — Daily Briefing" widget) | Outstanding section lines | `/api/agent-core-test/daily-summary` → dispatches `outstanding_agent` | AUTHORITATIVE |
| `app/(dashboard)/command-center/page.tsx` (its own Daily Briefing section — same endpoint as above) | Outstanding section lines | Same `/api/agent-core-test/daily-summary` | AUTHORITATIVE |
| `app/(dashboard)/historical-intelligence/page.tsx` | "Outstanding" (snapshot comparison) | `/api/daily-snapshot/*` → `agent_core/snapshots/snapshot_capture.py`, which explicitly documents "outstanding is captured ONLY via OutstandingAgent's TOTAL_OUTSTANDING capability" | AUTHORITATIVE |
| `components/charts/outstanding-history-chart.tsx` | trend line | Props (`DailySnapshot[]`) from the same snapshot data above — no query of its own | AUTHORITATIVE (inherited) |
| `app/(dashboard)/cash-flow/page.tsx` | "Outstanding" | `/api/accounts/cashflow` → internally calls `calculate_outstanding_analysis()` for its `total_outstanding` field | AUTHORITATIVE |
| `app/(dashboard)/pnl/page.tsx` | "Outstanding" (a P&L sub-metric) | `/api/accounts/pl` → `smart_accounts.calculate_pl()` → its own internal `load_all_billing()` payment-status heuristic (same estimation style Part 1 found, but here by deliberate design) | **NON-AUTHORITATIVE (legitimate)** — see note below |
| `components/predictions/cash-flow-tab.tsx` | "Total Outstanding" (forward projection input) | `/api/predictions/cash-flow` → billing register's own `outstanding_amount`, explicitly commented in-code as such | **NON-AUTHORITATIVE (legitimate, by design)** — this is exactly the "Predictions Cash Flow outstanding" the data-authority rule says to never unify onto |
| `components/tally/outstanding-tab.tsx` | "Outstanding" (Tally reconciliation view) | `/api/tally/outstanding` → a separate real Tally export (`tally_outstanding.xlsx`), explicitly commented in-code as "a distinct real source" | **NON-AUTHORITATIVE (legitimate, by design)** — Tally is the accounting system of record; this is a real reconciliation surface, not a competing headline |
| `components/tally/overview-tab.tsx` | "Outstanding" | Same Tally source as above (`useTallyOverview`) | **NON-AUTHORITATIVE (legitimate, by design)** |
| `app/(dashboard)/tally-sync/page.tsx` | "Total Outstanding" | `useLiveSyncTodaySummary()` → Tally live-sync summary (same Tally-export family as the two rows above) | **NON-AUTHORITATIVE (legitimate, by design)** |
| `lib/voice/query-responses.ts` (voice "what's my outstanding" response) | spoken text | `/api/outstanding-intelligence/current` → `OutstandingAgent`; response text literally says "from the authoritative Outstanding Intelligence pipeline" | AUTHORITATIVE |

## Classification counts

- **AUTHORITATIVE: 10** locations (2 of which, Command Center and Main Dashboard's own Daily Briefing widgets, were already correct even while the Main Dashboard headline metric right next to them, on the same page, was not).
- **NON-AUTHORITATIVE, legitimate by design: 5** (P&L, Predictions Cash Flow, Tally outstanding tab, Tally overview tab, Tally Sync) — all Tally-sourced or explicitly-modeled-for-a-different-purpose, each already carrying an in-code comment stating so before this phase.
- **NON-AUTHORITATIVE, bug: 1** — Main Dashboard headline. **Fixed this phase.**

## Note on P&L's "Outstanding" sub-metric

`pnl/page.tsx`'s Outstanding figure is billing-register-heuristic-derived, the same estimation *style* as the Main Dashboard bug — but here it is consistent with the rest of the page: P&L already models COGS as a flat 55% of revenue, admin as 2%, salaries as 8%, and every other line as an estimate, not a ledger-exact figure. Making just the Outstanding line ledger-exact while every other P&L line stays estimated would be inconsistent within the page itself. **Classified NON-AUTHORITATIVE (legitimate) and left unchanged** — this is a genuine case of "the existing paths serve legitimately different purposes" per this phase's own instruction, distinct from the Main Dashboard bug (which was a management KPI headline, explicitly meant to be the real number, accidentally computing an estimate instead).

## Confirmed: no independently-calculated alternative was newly introduced or newly unified onto

Forecasting SQLite, Predictions Cash Flow, and Working Capital's own outstanding figures were read only for this audit (to confirm what they are and that they remain untouched) — none was modified, and none was made to feed into any other display.

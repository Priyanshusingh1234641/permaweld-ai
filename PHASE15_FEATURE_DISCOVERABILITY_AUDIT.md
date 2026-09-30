# Phase 15, Part 2 — Navigation & Feature Discoverability Audit

Every row below is a real nav item from `next-app/components/layout/nav-config.ts`, cross-checked against its page's own `RequireRole allow={...}`. "Discoverability" reflects the state **after** Part 10's role-filtering fix (see `PHASE15_ROLE_JOURNEY_AUDIT.md`) — before that fix, every item below was rendered to every role, so the "hard to discover" question only meaningfully applies to whether a *permitted* role could find something, not whether it was rendered.

## Overview

| Page | Route | Nav group | Roles | Category | Discoverability |
|---|---|---|---|---|---|
| Dashboard | `/dashboard` | Overview | md | Core BI | Good — role home, first thing md sees |
| Command Center | `/command-center` | Overview | md | Smart Feature | Good |
| Daily Intelligence | `/daily-intelligence` | Overview | INTELLIGENCE_ROLES (md) | Smart Feature | Good, but see naming collision below |

## Operations

Data Entry, Sales, Sales Intelligence, Quotations, Invoices, Tender, Visits — all correctly grouped, each gated by its own real role set (`DATA_ENTRY_ROLES`, `SALES_ROLES`, `QUOTATION_ROLES`, `INVOICES_ROLES`, `TENDER_ROLES`). No duplication or scattering found.

## Accounts

P&L, Cash Flow, GST, Outstanding, Salary, Working Capital — all `ACCOUNTS_ROLES` (md/desk3), correctly grouped. **Customer Lookup** is filed in this group but gated `INTELLIGENCE_ROLES` (md-only) at the page level — a topical placement (it belongs beside Outstanding), not a role placement; its nav entry correctly carries the page's real, narrower role, so a desk3 user (who has `ACCOUNTS_ROLES`) correctly does not see it. Documented, not changed — the grouping is topically sound and the role is correct.

## Inventory

Stock Overview, Stock Movement, Stock Intelligence — `STOCK_ROLES` (md/desk4). **Import Planning** is filed here but gated `TALLY_ROLES` (md-only), same pattern as Customer Lookup above: correct role, topical grouping. desk4 (Stock) does not see it, correctly.

## Tally

Live Tally, Tally Connect, Sync — all `TALLY_ROLES` (md-only). No issues.

## Intelligence

Historical Intelligence, Analytics, Quarter Validation, Predictions, Reports, Presentation Maker — all `INTELLIGENCE_ROLES` (md-only). **Doc Reader** is gated `RAG_SEARCH_ROLES` (md/desk1/desk2/desk3), wider than the rest of the group — correctly reflected in its own `roles` value, so it is the one Intelligence-group item desk1/desk2/desk3 actually see.

## AI & Automation

AI Command Center, Agent Insights, Automation Center, Approval Center — md-only, correctly gated. Forecasting, RAG Search — see roles above. **CA Chat** is gated `ACCOUNTS_ROLES` (md/desk3) despite living in this group, per the user's own explicit Batch 5 instruction to group it with Intelligence/AI rather than Financial Operations — a deliberate, documented placement, not an error. **Alert Center** and **Alert History** are the only two items with `roles: []` (all 5 roles) — correctly the widest-visibility items in the app. **Recommendations** is `INTELLIGENCE_ROLES` (md-only).

## Communication / Admin

Gmail (`RAG_SEARCH_ROLES`), Admin Users/Settings (`ADMIN_ROLES` = md-only). No issues.

## Named Smart Features — scrutinized as instructed

| Feature | Route | Verdict |
|---|---|---|
| Daily Intelligence | `/daily-intelligence` | Real, distinct page (LLM-generated daily narrative + tabs). Keep separate — see naming note below. |
| Historical Intelligence | `/historical-intelligence` | Real, distinct page (multi-period trend comparison). Previously **not linked from anywhere except its own nav item** — Command Center's own "What Changed Since Last Snapshot" section computes closely related day-over-day deltas with no path to the fuller history. **Fixed**: added a cross-link (see `PHASE15_SMART_FEATURE_CONSOLIDATION.md`). |
| Outstanding Intelligence | `/outstanding` (Accounts group) | Real, authoritative OutstandingAgent-backed page. Correctly the sole Outstanding surface for desk3/md's daily use. |
| Stock Intelligence | `/stock-intelligence` | Real, distinct from Stock Overview/Movement (those are raw data views; this is the analysis layer). Grouped together in Inventory — good. |
| Quotation Intelligence | Rendered inside `/quotations` (a tab), not a separate route | Correctly consolidated already — not a discoverability gap. |
| Command Center | `/command-center` | Real, md-only aggregation dashboard (snapshot deltas, daily briefing section, alert teasers). See Part 4/5 for its own UX findings. |
| Alert Center | `/alert-center` | Real, all-role page. Well-discoverable (nav item every role sees). |
| Alert History | `/alert-history` | Real, all-role page, correctly adjacent to Alert Center in nav. |
| Recommendations | `/recommendations` | Real, md-only page. Was previously **not linked from Command Center's own "Daily Briefing → Important Actions" section**, despite that section being a curated subset of the same recommendation feed. **Fixed**: added a cross-link. |
| Voice Assistant | Floating button, all pages | Not a route — a persistent widget. See `PHASE15_VOICE_DISCOVERABILITY_AUDIT.md`. |

**Conclusion for "should these remain separate":** yes, in every case above except the two cross-links added. Each page computes or displays something the others do not (different time granularity, different data authority, different generation mechanism); merging any pair would either hide functionality or blur which output is authoritative (a real risk given the Total Outstanding dual-calculation finding below). No consolidation was implemented — only the 2 safe, additive cross-links.

## Naming collision found (Part 4/5 evidence) — "Daily Briefing"

Traced to source (`lib/api/daily-intelligence.ts`, `daily_summary.py`, `services/daily_summary.py`'s own doc comments) to get this precise, not approximate:

1. Main Dashboard's `daily-business-intelligence.tsx` ("Good Morning — Daily Briefing") and Command Center's own "Daily Briefing" section call the **exact same endpoint** (`getDailySummary()` → `/api/agent-core-test/daily-summary`, Phase 1's deterministic, template-composed briefing — explicitly documented in `fastapi_service/services/daily_summary.py` as "NOT an LLM call"). These two are not a data disagreement risk — they show identical data on two different pages, which is presentation duplication (mildly redundant for md, who can see both), not a computation risk.
2. `/daily-intelligence`'s "Daily Briefing" tab calls a **different** endpoint (`getDailyBriefing()` → `/api/command-center/daily-briefing`), which is the LLM-generated briefing (`agents/orchestrator.py`) — genuinely different content under the identical label.

So the real problem is narrower than "3 different mechanisms": it is specifically that the **LLM-generated** briefing (`/daily-intelligence`) and the **deterministic, template-composed** briefing (Dashboard + Command Center, same data) share one label with zero visual distinction, while a user has no way to know from the label alone that one can synthesize free-form language and the other can only recombine numbers already shown elsewhere on the same page. **Not renamed this phase** — see `PHASE15_SMART_FEATURE_CONSOLIDATION.md` for why this was classified as a product decision rather than a safe-now text fix, and for proposed alternative names.

## Duplication / scattering — summary

No functional duplication was found (no two pages compute the same figure and disagree, except the CRITICAL Total Outstanding case in `PHASE15_DASHBOARD_UX_AUDIT.md`, which is a calculation-path issue, not a navigation one). The only scattering found was the two missing cross-links (fixed) and the label collision (documented, not fixed).

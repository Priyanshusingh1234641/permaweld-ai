# FRONTEND_MIGRATION_STATUS.md — Phase 8 Part 25

Per explicit instruction, Phase 8 did **not** attempt to migrate all 27
legacy Vite pages. `web/` remains fully intact and untouched — every route
in `web/src/App.tsx` still works exactly as before this phase.

## Built in `next-app/` this phase (real APIs, no fake data)

| Page | Route | Backing API(s) |
|---|---|---|
| Application Layout (Sidebar, TopBar, Command Bar, User Menu, Dark Mode) | shared | n/a (chrome) |
| Login | `/login` | `POST /api/auth/{login,reset-password}` |
| Dashboard | `/dashboard` | `GET /api/overview`, `/api/overview/years`, automation-status, approvals |
| AI Command Center | `/agents` | `GET /api/agent-core/operations/health` |
| Agent Detail | `/agents/[agentId]` | health + automation-status (circuit breaker, failures) |
| Automation Center (incl. Kill Switch) | `/automation` | `GET/POST /api/agent-core/operations/*` |
| Approval Center | `/approvals`, `/approvals/[id]` | `GET/POST /api/agent-core/approvals/*` |
| Insights Center | `/insights` | `GET /api/agent-core/approvals` (derived — see below) |
| Role-gated fallback | `/unavailable` | n/a |

## Explicitly NOT built (real gap, not hidden)

Every item below appears in the sidebar per Part 4's own instruction ("only
show pages that actually exist... unavailable sections should clearly show
NOT IMPLEMENTED/COMING SOON") — rendered disabled with a "Soon" badge
(`components/layout/nav-config.ts`), never a dead link, never fake data:

**Sales**: Dashboard, Quotations, Invoices, Customers, Visits — real Express/
FastAPI routes exist (`sales.routes.ts`, `quotation.routes.ts`,
`invoices.routes.ts`, `visitTracker.routes.ts`) but were out of Phase 8's
stated priority list.

**Accounts**: P&L, Cash Flow, GST, Outstanding, Salary — `accounts.routes.ts`
exists; not in Phase 8's priority list. Note: "Outstanding" here would be
the *business* ledger view, distinct from the Approval/Insights Center's
outstanding-*risk* content, which is built.

**Inventory**: Stock Overview, Stock Movement, Reconciliation, Import
Planning — `stock.routes.ts`, `importPlanning.routes.ts` exist; not
prioritized.

**Tally**: Live Tally, Sync, Tally Reports — `tally.routes.ts`,
`tallyConnect.routes.ts` exist; not prioritized.

**AI Center**: Forecasting, RAG Search, Reports — `forecasting.routes.ts`,
`search.routes.ts`, `reports.routes.ts` exist; not prioritized this phase.

**Automation**: Workflows — there is no production "workflow trigger" or
"workflow history list" endpoint at all (see
`PHASE8_FRONTEND_ARCHITECTURE_AUDIT.md` §7) — this would need new backend
work, not just a new page, so it is marked coming-soon rather than built
against a test-only endpoint.

**Admin**: Users, Roles, Settings — `admin.routes.ts`, `settings.routes.ts`
exist (md-only user management); not prioritized this phase.

## A note on "Insights Center"

There is no dedicated, persisted "insights feed" API anywhere in this
codebase — an insight only ever exists as the `insight` object briefly
returned by `/agent-core-test/workflow/test` (test-only, never called by
this production UI) or, durably, as the `ApprovalCandidate`/`ApprovalRecord`
that workflow produces when risk warrants one. The Insights Center is
therefore explicitly built as a **view over real Approval Center data**,
grouped by risk — not a separate feature backed by fabricated content. This
is stated in the page itself (a visible "Source: `/agent-core/approvals`"
note), not just in this document.

## Migration guidance for a future phase

If a future phase migrates one of the "coming soon" sections, the existing
Express/FastAPI routes above are already real and production-ready — the
work is new Next.js pages/components against them, following the same
pattern this phase established (`lib/api/*.ts` module → typed hook →
page/component, loading/empty/error states, no fabricated data). "Workflows"
is the one exception: it needs new backend capability (a production event-
ingestion or workflow-history endpoint) before any frontend page for it
would have real data to show.

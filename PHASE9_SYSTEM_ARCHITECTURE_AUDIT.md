# PHASE9_SYSTEM_ARCHITECTURE_AUDIT.md — Part 2

Verified against current source this session (not assumed from prior
reports, though they were read first per Part 1 and are consistent with
what follows).

## Topology

```
Browser
  ├─ web/          Vite + React 19 + react-router-dom v7  — port 5173 (dev)
  │                 27 role-gated pages, legacy but fully live/functional
  └─ next-app/      Next.js 16 App Router + TypeScript      — port 3000 (dev)
                     8 pages (Dashboard, AI Command Center + detail,
                     Automation Center, Approval Center + detail, Insights,
                     Login), md-only content, Phase 8

Both frontends → same-origin dev proxy → Express (server/, port 4000)
                                            │
                                            ├─ auth (JWT, bcrypt/legacy-sha256)
                                            ├─ role gate (requireAuth/requireRole)
                                            ├─ node-cron scheduler (3 jobs, unchanged since Phase 1)
                                            └─ pyClient (axios, x-internal-secret header, 1-retry-on-ECONNREFUSED)
                                                  │
                                                  ▼
                                    FastAPI (fastapi_service/, port 8000)
                                            ├─ shared-secret middleware (all paths except /health, gmail oauth)
                                            ├─ 30 routers, ~140 endpoints (full inventory: PHASE9_API_INVENTORY.md)
                                            └─ imports Python business logic directly (same process, same interpreter)
                                                  │
                                                  ▼
                        Python business logic (repo root + utils/)
                          smart_accounts.py, forecasting.py, database.py,
                          utils/{sales,stock,tender,tally,outstanding}_loader.py
                                                  │
                                                  ▼
                        Data sources: Excel workbooks (data/desk*_*/, data/stock/),
                        SQLite (data/permaweld.db), Tally (never connected — see below)

                        agent_core/  (isolated package, imports FROM the
                        business-logic layer above, imported BY nothing in
                        it — one-directional, confirmed by grep, unchanged
                        since Phase 1)
                          agents/ (7) → registry → dispatcher → orchestration
                          → automation (event router, dedup, kill switch)
                          → approval (state machine) → actions (safe, record-only)
                          → operations (health, retry, circuit breaker, rate limiting)

    Separate, not part of the live stack: login_dashboard.py (Streamlit,
    port 8501, launched only via a manual `streamlit run` command — no npm
    script starts it), agents/orchestrator.py::MasterOrchestrator (Command
    Center's own engine, structurally separate from agent_core, confirmed
    non-importing in both directions since Phase 1).
```

## Next.js Frontend (`next-app/`)

Built Phase 8. App Router, TypeScript, Turbopack, TanStack Query (server
state), Zustand (session + lightweight UI state only), Tailwind v4. Talks
to Express via a same-origin rewrite proxy (`next.config.ts`) — no CORS
change to Express was needed. 8 pages, all requiring the `md` role at the
backend (not just the frontend) because every API they call is `md`-only.
Full detail: `PHASE8_COMPLETION_REPORT.md`, `FRONTEND_MIGRATION_STATUS.md`.

## Legacy Vite Frontend (`web/`)

Untouched by Phases 8-9. React 19 + `react-router-dom` v7, Tailwind v4,
Zustand (session only), Recharts. 27 pages under `src/pages/`
(`App.tsx`'s own route table), each wrapped in `RoleRoute allow={[...]}`.
Access token in memory, refresh via httpOnly cookie — identical mechanism
`next-app/` reuses. This remains the only frontend with working pages for
`desk1`-`desk4` roles; every `next-app/` page needs `md`.

## Express API (`server/`)

37 route files (`server/src/routes/*.ts`), mounted under `/api/*` in
`server/src/index.ts`. `helmet()`, global `express-rate-limit` (120/min per
IP on all of `/api`), a stricter login limiter (5/15min on
`/api/auth/login`). Every route file but `auth.routes.ts` requires
`requireAuth`; most also apply a router-level `requireRole(...)`; three
(`admin.routes.ts`, `settings.routes.ts`, `scheduler.routes.ts`) instead
gate per-route with an inline `requireMd` check — verified this is a real,
enforced 403, not just UI hiding (Part 6/13). Two route files
(`alerts.routes.ts`, `dataEntry.routes.ts`) apply **no role restriction
beyond authentication** — any of `md`/`desk1`-`4` can read alerts and
**write** new sales/billing/tender/stock/outstanding entries — see
`PHASE9_SECURITY_AUDIT.md` for whether this is intentional design (matches
the legacy Streamlit app's own unrestricted pages) or worth a policy
review.

## FastAPI (`fastapi_service/`)

30 routers, ~140 endpoints (`PHASE9_API_INVENTORY.md`). No auth/session of
its own — trusts Express's JWT check entirely, gated instead by a shared
secret (`x-internal-secret` header) checked in `main.py`'s own middleware
for every path except `/health` and the Gmail OAuth callback (both must be
browser-reachable directly). Agent-core routers additionally re-check
`role` (forwarded in the request body by Express) as defense in depth —
confirmed real, not decorative, by the Phase 5-7 security tests and this
phase's own spot checks (Part 13).

## Python Business Logic

`smart_accounts.py` (P&L, GST, salary, working capital, and — since Phase
2.5 — corrected outstanding), `forecasting.py` (revenue/demand/inventory
forecast, risk analysis), `database.py`/`database_builder.py` (SQLite
schema/population), `utils/*_loader.py` (one per domain: sales, stock,
tender, tally, outstanding). **One confirmed, still-live bug found and
fixed this phase**: `utils/outstanding_loader.py`'s own `load_outstanding()`
had the identical header-row bug `smart_accounts.py` had before Phase 2.5
— see `DATA_AUTHORITY_FINAL_AUDIT.md` for full detail; fixed this session
(§19 in the completion report).

## Agent Core (`agent_core/`)

7 agents (`FinancialAgent`, `BusinessMonitoringAgent`, `InventoryAgent`,
`OutstandingAgent`, `SalesIntelligenceAgent`, `ForecastingAgent`,
`TallyAgentAdapter`), a registry, dispatcher, event router, multi-agent
orchestrator, insight combiner (data-authority + data-quality rules),
approval engine (7-state machine), safe-action framework (6 record-only
actions, 8 structurally-forbidden categories), and an operations layer
(health, retry, circuit breaker, kill switch, rate limiting — Phase 7).
Confirmed, again this phase (Part 9), zero write/messaging/Tally-mutation
calls anywhere in this package's own code.

## Tally Integration

`tally_agent.py`/`tally_mcp.py`/`tally_master.py` (Claude tool-use agent
over Tally's XML API) plus a separate, column-mismatched
`utils/tally_loader.py` (documented since Phase 1, still unreconciled —
two genuinely-live paths, not one dead + one live). **Tally itself has
never been reachable from this environment in any of the 9 phases** —
`tally_mcp.is_connected()` returns `False` again this session, confirmed
live. Every "Tally" capability in this app (`TallyAgentAdapter`'s `run()`
path, `fastapi_service/routers/tally.py`'s own live-fetch endpoints) is
therefore **structurally correct but empirically untested end-to-end**,
unchanged across every phase.

## Excel / Data Sources

`data/desk1_sales/sales_data.xlsx` (5 fiscal years, 3,309 records),
`data/desk3_accounts/outstanding_data.xlsx` (75 bills, 2 sheets),
`data/stock/stock_data.xlsx` (140 products), plus tender/billing workbooks
per desk. Full freshness in `DATA_FRESHNESS_MATRIX.md`.

## SQLite (`data/permaweld.db`)

8 tables (`products`, `customers`, `sales`, `stock`, `outstanding`,
`fx_rates`, `sync_log`, `sqlite_sequence`). This is the **non-authoritative**
outstanding pipeline the Data Authority rule (Part 7) exists to guard
against — see `DATA_AUTHORITY_FINAL_AUDIT.md`.

## Authentication

JWT (`server/src/auth/jwt.ts`), access token in memory only (never
`localStorage`), refresh token as an `httpOnly`/`sameSite: strict` cookie.
`bcrypt` for current accounts, a legacy unsalted-SHA256 path that forces a
one-time password reset on next login. Identical in both frontends.
FastAPI has no authentication of its own by design (Part 1's own original
finding, unchanged).

## Role System

Exactly 5 roles, read from `users.json`, never invented in any of the 9
phases: `md` (cross-desk administrative authority), `desk1`-`desk4`
(single-business-area). Full matrix: `ROLE_ACCESS_MATRIX.md`.

## Automation, Approval Engine, Safe Actions

Built Phases 5-7, re-verified live this phase (Part 12/11) — see
`PHASE9_COMPLETION_REPORT.md` §"Workflow/Approval/Automation Validation"
for the live re-test results, and `AUTOMATION_ARCHITECTURE_AUDIT.md` /
`APPROVAL_ARCHITECTURE_AUDIT.md` (Phase 5/6) for the original design
rationale, still accurate against current code.

# PHASE9_API_INVENTORY.md — Part 3

Every FastAPI router (`fastapi_service/main.py`) has exactly one Express
mount (`server/src/index.ts`) — verified by direct cross-reference, no
orphans either direction. Express additionally has 3 routers with no
FastAPI counterpart (`admin`, `scheduler`, `settings` — pure Express,
correctly so: they manage `users.json`/`node-cron`/`.env` directly, nothing
FastAPI needs to do). Full per-route grep output available on request; this
document classifies at router level (the level roles are actually gated
at) with endpoint-level detail called out wherever the classification
differs within a router.

## Classification legend

- **PRODUCTION READY** — real data, real auth, live-verified this or a
  prior phase, no known correctness bug.
- **AUTHENTICATED** — behind `requireAuth` (JWT required), no further role
  restriction.
- **ROLE RESTRICTED** — behind `requireAuth` + `requireRole(...)` (router-
  level or per-route).
- **TEST ONLY** — explicitly a test harness, never called by production UI
  code, named as such in its own source.
- **INTERNAL ONLY** — reachable only from FastAPI→Express, or intentionally
  not browser-facing (shared-secret-gated, not JWT-gated).
- **BROKEN** — confirmed non-functional against real data or real
  environment.
- **DEPRECATED / UNUSED** — exists, not deleted, not called by any live
  frontend.

## Router-level inventory

| Router | Role gate | Classification | Notes |
|---|---|---|---|
| `auth` | none (public) | PRODUCTION READY | login/refresh/logout/reset-password — the one legitimately unauthenticated router |
| `overview` | `md` | PRODUCTION READY | dashboard KPIs, cached 5 min |
| `accounts` | `md`,`desk3` | ROLE RESTRICTED / PRODUCTION READY | outstanding fixed Phase 2.5; aging fixed Phase 3; `working-capital`'s `receivables` field uses a *different* billing-derived calc than `outstanding` — same number should not be assumed equal, see `DATA_AUTHORITY_FINAL_AUDIT.md` |
| `sales` | `md`,`desk1` | PRODUCTION READY | 3,309 real records, 85 days stale |
| `stock` | `md`,`desk4` (writes); `/summary`,`/products*` open to any authenticated role by design | PRODUCTION READY | `/dispatch` is the one write endpoint, `desk4`/`md` only |
| `tender` | `md`,`desk2` | PRODUCTION READY | |
| `client` | `md` | PRODUCTION READY, **one live bug fixed this phase** | per-client outstanding lookup used the broken `utils/outstanding_loader.py` sheet1 path — fixed, see `DATA_AUTHORITY_FINAL_AUDIT.md` |
| `data_entry` | any authenticated role (no role restriction) | AUTHENTICATED — **flagged for review, not a bug** | write endpoints (`/sales`, `/billing`, `/tender`, `/stock-in`, `/stock-dispatch`, `/outstanding-update`) have no per-desk restriction; matches the legacy Streamlit app's own design, worth a deliberate policy decision — see `PHASE9_SECURITY_AUDIT.md` |
| `tally` | `md` | PRODUCTION READY structurally, **untested live** | Tally never reachable in this environment (any phase) |
| `alerts` | any authenticated role (no role restriction) | AUTHENTICATED | intentional — company-wide alerts, matches legacy app |
| `predictions` | `md` | PRODUCTION READY | `cash-flow`'s `critical_amt` sub-field reads the (now-fixed) outstanding sheet1 path; unaffected in practice since no >360-day bucket exists in current data |
| `analytics` | `md` | PRODUCTION READY | |
| `quotation` | `md`,`desk1`,`desk2` | PRODUCTION READY | generates real PDFs, `reportlab` dependency confirmed present |
| `visit_tracker` | `md`,`desk1` | PRODUCTION READY | |
| `backup` | `md` | PRODUCTION READY | see `BACKUP_RECOVERY_AUDIT.md` for what it actually backs up |
| `reports` | `md` | PRODUCTION READY | |
| `tally_connect` | `md` | PRODUCTION READY structurally, **untested live** | same Tally-unreachable caveat |
| `forecasting` | `md` | PRODUCTION READY, labeled-stale | forecasts explicitly labeled with method/staleness, never presented as guaranteed |
| `import_planning` | `md` | PRODUCTION READY, one known internal quality issue | `get_sales_velocity()` (used by `/velocity`) is misleadingly named — a stock-value quartile, not real movement velocity (documented since Phase 4, not fixed — not this phase's endpoint to fix, no confirmed live-impact bug, just a naming/quality concern) |
| `invoices` | `md`,`desk1` | PRODUCTION READY | |
| `presentation` | `md` | PRODUCTION READY | |
| `doc_reader` | `md`,`desk1`,`desk2`,`desk3` | PRODUCTION READY | |
| `gmail` | `md`,`desk1`,`desk2`,`desk3` | PRODUCTION READY (OAuth-dependent) | `/oauth/callback` is the one public path (must be browser-reachable for Google's redirect) |
| `notifications` | `md` | PRODUCTION READY | |
| `live_sync` | `md` | PRODUCTION READY | |
| `quarter_validation` | `md` | PRODUCTION READY | |
| `command_center` | `md` | PRODUCTION READY | powers the legacy Command Center page (`MasterOrchestrator`, separate from `agent_core`) |
| `search` | `md`,`desk1`,`desk2`,`desk3` | PRODUCTION READY | |
| `agent_core_test` | `md` (single-agent routes vary: `md`+1 desk each, matching each agent's own role) | **TEST ONLY** | explicitly named/documented as a manual test API since Phase 2; `/events/test`, `/workflow/test` are the *only* way to produce a new insight/approval today — see `PHASE8_FRONTEND_ARCHITECTURE_AUDIT.md` §7; never called by `next-app`'s production UI |
| `agent_core_approvals` | `md` | PRODUCTION READY | full state machine, live-verified Phases 6/7/8, re-verified this phase (Part 11) |
| `agent_core_operations` | `md` | PRODUCTION READY | health/automation-status/kill-switch; one test-only sub-route (`/operations/test/simulate-transient-failure`) clearly named as such |
| `health` (FastAPI) | none (public) | PRODUCTION READY | deliberately unauthenticated liveness probe, `{"status": "ok"}` only — **not** a real health check, see `AUTOMATION_HEALTH_REPORT.md` (Phase 7) for the real one |

**Express-only** (`admin`, `scheduler`, `settings`): all `md`-only via
inline `requireMd` checks (verified real, not just router-level — see
`PHASE9_SECURITY_AUDIT.md`), all PRODUCTION READY.

## Explicitly BROKEN (not live-reachable — dead files, not part of any
router above)

`api/main.py` (broken import, confirmed since Phase 1, never registered
anywhere), `agents/sales_agent.py` / `agents/tender_agent.py` (schema
mismatch against real data; `sales_agent.py` confirmed to crash with
`KeyError: 'status'` on invocation, Phase 4), `agents/data_analysis_agent.py`
(broken import). None of these are imported by any live router — they are
inert files, not reachable APIs, carried forward unfixed across every
phase per each phase's own explicit scoping decision.

## DEPRECATED / UNUSED

`login_dashboard.py` (Streamlit, port 8501) — the predecessor to the
current Express/FastAPI/React stack, launched only by a manual `streamlit
run` command, not started by any `npm` script, not proxied by anything in
the live stack. Still imports and uses `utils/outstanding_loader.py`,
`utils/sales_loader.py`, etc. directly — so this session's outstanding-
loader fix (§ Part 7/19) also benefits it, incidentally, without this
phase needing to touch it. `agents/prediction_agent.py`,
`agents/financial_agent.py` (old, root-level) — superseded by
`agent_core/agents/financial_agent.py`, confirmed unregistered/unused since
Phase 2. `utils/outstanding_loader.py::get_outstanding_summary()` — real,
fixed this phase, but has zero live callers anywhere in the current
codebase (checked by grep) beyond its own module's `__main__` block.

## Verified this phase (Part 13 spot checks, live)

`GET /api/agent-core/operations/health` — 401 no token, 403 `desk1`, 200
`md` (re-verified, same result as Phase 8). `GET /api/overview` — 401/403/200
identical pattern. `POST /api/agent-core/operations/kill-switch/activate` —
403 for `desk1`. Full live re-verification transcript:
`PHASE9_COMPLETION_REPORT.md` §"Security Results".

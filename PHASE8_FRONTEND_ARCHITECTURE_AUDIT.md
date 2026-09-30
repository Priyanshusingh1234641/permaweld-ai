# PHASE8_FRONTEND_ARCHITECTURE_AUDIT.md — Part 1

Inspected directly: `web/` (all of `src/`), `server/src/routes/*.ts`,
`server/src/middleware/auth.ts`, `server/src/auth/*.ts`,
`fastapi_service/main.py`, `fastapi_service/routers/{overview,
agent_core_operations,agent_core_approvals,agent_core_test}.py`,
`agent_core/agents/*.py` (for capability constants), `users.json`.

## 1. Existing frontend architecture

`web/` — Vite 8 + React 19 + `react-router-dom` v7, **not** Next.js. Already
closer to the Phase 8 target stack than a typical legacy app: Tailwind v4
(`@tailwindcss/vite`, CSS-first `@theme` tokens, no `tailwind.config.js`),
Zustand 5, Recharts 3, `lucide-react`, and Radix primitives
(`@radix-ui/react-slot`, `@radix-ui/react-tabs`) — i.e. shadcn/ui's own
dependency shape without shadcn's CLI/copy-paste convention actually
adopted. 27 pages under `src/pages/`, one shared `AppLayout` (`Sidebar` +
scrollable `<main>`), route-level role gating via a custom `RoleRoute`
wrapper (not middleware). No TanStack Query, no React Hook Form/Zod, no
TypeScript path aliases beyond Vite defaults. This is the system Phase 8
must run **alongside**, unmodified except where explicitly noted below.

## 2. Existing authentication

- **Login**: `POST /api/auth/login {username, password}` → either
  `{accessToken, user: {username, role, name}}` or, for a legacy
  unsalted-SHA256 account, `{mustReset: true, resetToken}` (must then call
  `POST /api/auth/reset-password {resetToken, newPassword}`, which returns
  the same `{accessToken, user}` shape).
- **Token storage**: the access token (JWT, 15 min expiry, HS256, signed
  with `JWT_SECRET`) lives **only in memory** — a plain Zustand store
  (`authStore.ts`), never `localStorage`/`sessionStorage`. The refresh
  token (7 day expiry, separate `JWT_REFRESH_SECRET`) is an `httpOnly`,
  `sameSite: strict` cookie (`refresh_token`) — never readable by
  JavaScript in either frontend.
- **Silent refresh**: `POST /api/auth/refresh` (cookie sent automatically
  via `credentials: 'include'`, no body) → new `{accessToken, user}`, or
  `401` if the cookie is missing/invalid/expired. The Vite app calls this
  once on every hard page load (`App.tsx`'s bootstrap `useEffect`) to
  restore a session, and again reactively from `apiFetch()`'s wrapper on
  any `401` response before giving up and clearing the session.
- **Logout**: `POST /api/auth/logout` clears the cookie server-side.
- Every authenticated request carries `Authorization: Bearer <accessToken>`
  — added by `apiClient.ts::apiFetch()`, never a cookie for the access
  token itself.

**Phase 8 reuses this exactly, unmodified.** The Next.js app is a second
HTTP client to the same Express auth routes — not a second auth system.
Login/refresh/logout call the identical endpoints with the identical
request/response shapes; the refresh cookie is shared by domain, not by
frontend framework, so a session established in one app is not
automatically visible in the other (different origin/port — see §3), but
both authenticate against the same `users.json`/JWT secrets.

## 3. API base URLs

- **Vite dev** (`web/`, port 5173): proxies `/api/*` → `http://localhost:4000`
  (`vite.config.ts`'s `server.proxy`) — same-origin from the browser's
  perspective.
- **Express** (port 4000, `FASTAPI_URL` default `http://127.0.0.1:8000`):
  the real API surface; every business/agent-core route lives under
  `/api/*` here.
- **FastAPI** (port 8000): never called directly by any browser — gated by
  an `x-internal-secret` header only Express's `pyClient` sends; the one
  browser-reachable exception is `GET /health` (unauthenticated liveness
  probe) and the Gmail OAuth callback.
- **Phase 8 decision**: the new `next-app/` uses the identical proxy
  pattern via `next.config.ts` rewrites (`/api/:path* → http://localhost:4000/api/:path*`)
  rather than calling Express cross-origin. This means **zero Express CORS
  changes are needed** — the browser always talks same-origin to whichever
  dev server (5173 or the Next.js port) it loaded from, and that dev
  server's own proxy forwards to Express. This was chosen specifically to
  avoid touching `server/src/index.ts`'s existing `cors({origin:
  env.webOrigin, credentials: true})` (currently pinned to the Vite
  origin) — extending it to a second origin was avoidable, so it was
  avoided, per "modify existing business logic unnecessarily."

## 4. API response formats

Every Express route in this codebase returns FastAPI's JSON body verbatim
(no envelope, no `{data: ...}` wrapper) on success, and forwards FastAPI's
real status code + body on error via `forwardFastApiError` (the pattern
Phase 6 established, retrofitted onto every remaining agent-core route
during Phase 7 after a real bug was found — see
`PHASE7_COMPLETION_REPORT.md` §16). A handful of older, non-agent-core
routes (e.g. `overview.routes.ts`) instead call `next(err)` on failure,
which the generic `errorHandler` always turns into a bare `{"error":
message}` with status `500` regardless of the real upstream status — this
is pre-existing behavior, **not modified this phase** (out of scope: Phase
7's fix was deliberately limited to the agent-core routes it was already
touching for Part 8's rate limiting).

Exact shapes for the APIs Phase 8 actually consumes are recorded in
`API_INTEGRATION_MAP.md`.

## 5. Existing role restrictions

Roles are `md`, `desk1`, `desk2`, `desk3`, `desk4` — read from `users.json`
via `getUser()`, never invented. Two independent gates, both real:

1. **Express** — `requireRole(...roles)` middleware, checked from the JWT's
   own `role` claim (never trusted from a request body).
2. **FastAPI** — re-checks the `role` Express forwards in the request body
   (FastAPI has no session of its own — see
   `PHASE1_ARCHITECTURE_VERIFICATION.md`), as defense in depth.

**Every one of Phase 8's 7 priority pages is gated to `md` alone** at the
Express layer:
- `overview.routes.ts` → `requireRole("md")` (whole router).
- `agentCoreOperations.routes.ts` → `requireRole("md")` (whole router —
  health, automation-status, kill-switch).
- `agentCoreApprovals.routes.ts` → `requireRole("md")` (whole router).

This is not a Phase 8 choice — it is the existing, unmodified role system,
identical to the Vite app's own `/overview` and `/command-center` routes
already being `md`-only (`App.tsx`, `RoleRoute allow={['md']}`). Phase 8's
navigation must reflect this honestly: a `desk1`-`desk4` user who reaches
the Next.js app sees no working AI/Automation/Approval/Dashboard content
because the backend itself has none to give them, not because the frontend
chose to hide it. See `DESIGN` for how this is surfaced rather than
producing a wall of silent 403s.

## 6. Which APIs are production-ready

All genuinely backend-persisted, non-test-harness, already-live-verified
(Phase 5-7) endpoints:

| API | Role | Notes |
|---|---|---|
| `POST /api/auth/{login,refresh,logout,reset-password}` | any | existing auth, reused as-is |
| `GET /api/overview?year=` , `GET /api/overview/years` | md | dashboard KPI source |
| `GET /api/agent-core/operations/health` | md | 6 real component checks + (Phase 8 addition, see below) per-agent name/description/capabilities |
| `GET /api/agent-core/operations/automation-status` | md | kill switch, circuit breakers, recent failures/workflows, rate limits, data quality summary |
| `GET /api/agent-core/operations/kill-switch` | md | read |
| `POST /api/agent-core/operations/kill-switch/{activate,deactivate}` | md | mutating, audited |
| `GET /api/agent-core/approvals`, `GET .../:id` | md | approval list/detail |
| `POST /api/agent-core/approvals/:id/{review,approve,reject,execute}` | md | mutating, state-machine-guarded |

**Phase 8 backend addition** (documented, not hidden): `agent_core/operations/component_health.py::check_agent_registry()`
now also returns `agent_details: [{agent_id, agent_name, description,
capabilities}]` per registered agent — previously only `registered_agents`
(bare ids) was exposed anywhere via HTTP, and the spec's own Agent Card
example (Part 7) requires a name and capability list no existing endpoint
provided. This reads only static class/module attributes already present
in every agent's source (never executes an agent, never adds a new
endpoint — it enriches the existing, already-`md`-gated `/operations/health`
response). Verified this phase: all 51 Phase 7 tests still pass unchanged.

## 7. Which APIs are test-only

`/api/agent-core-test/*` — **every** route under this prefix, by this
codebase's own naming and every prior phase's own documentation
(`agent_core_test.py`'s module docstring: "Manual test API"). This
includes `/financial`, `/business-monitoring`, `/inventory`, `/outstanding`,
`/sales`, `/forecasting`, `/events/test`, `/workflow/test`, and Phase 7's
`/operations/test/simulate-transient-failure`.

**Consequence for Phase 8, stated explicitly**: `/workflow/test` is, today,
the *only* code path in this entire application that produces a new
`ApprovalCandidate` (and therefore new content for the Approval Center /
Insights Center). There is no production-side "trigger a workflow" or
"ingest a real event" endpoint — Phase 5 deliberately scoped live
execution to manual/test triggers only (`SAFE_TRIGGER_TYPES`), and no later
phase added a production trigger. This is a genuine, pre-existing gap, not
something Phase 8 is chartered to close. **The Next.js production UI
therefore never calls anything under `/agent-core-test/*`** — the Approval
Center and Insights Center are read/decision-only views over whatever
`ApprovalRecord`s already exist in the (in-memory) Approval Engine at any
given moment; they can legitimately be empty on a fresh backend restart,
and the UI must show that honestly (empty state, not a fabricated example).
Seeding real approval data for demonstration/testing purposes is done the
same way Phase 7 did it — direct `curl`/script calls to `/workflow/test`
outside the production UI, during live verification only (§ Part 30).

## Summary — Phase 8 API surface

Every module in `next-app/lib/api/` maps 1:1 to a row in the "production-
ready" table above, plus `auth.ts` for the reused login/refresh/logout
flow. No module for `/agent-core-test/*` exists in the production API
client — deliberately.

# DEPLOYMENT_READINESS.md — Part 15

Documentation only — **nothing was deployed, and no production system was
touched, by this phase.**

## Required services

| Service | Technology | Port (dev) | Purpose |
|---|---|---|---|
| FastAPI | Python 3.14 / Uvicorn | 8000 | Business logic, Agent Core, Tally integration |
| Express | Node.js / TypeScript | 4000 | Auth, JWT, role gate, API surface, node-cron scheduler |
| Vite (`web/`) | React 19 | 5173 (dev) | Legacy frontend, full 27-page feature set, all 5 roles |
| Next.js (`next-app/`) | Next.js 16 | 3000 (dev) | Command Center frontend, `md` role only, 8 pages |

All four are independent processes. Express is the only one every other
piece depends on directly (FastAPI has no inbound dependency on Express,
but nothing reaches FastAPI except through it in the intended topology).

## Startup order

1. **FastAPI** first (Express's `pyClient` will retry once on
   `ECONNREFUSED`, but a clean start avoids relying on that).
2. **Express** second (needs `FASTAPI_URL` reachable; starts the
   node-cron scheduler on boot — confirmed unchanged, 3 jobs, every phase
   since Phase 1).
3. **Frontends** (`web/`, `next-app/`) any time after Express is up — both
   proxy `/api` to it, so a frontend that loads before Express just shows
   failed requests until Express answers; no crash, no special ordering
   requirement beyond "Express should be reachable before a user submits
   a request."

## Environment variables required

Full table with descriptions: `PRODUCTION_CONFIGURATION_AUDIT.md`. Names
only, repeated here for the deployment checklist: `JWT_SECRET`,
`JWT_REFRESH_SECRET`, `FASTAPI_SHARED_SECRET`, `FASTAPI_URL`,
`FASTAPI_PORT`, `SERVER_PORT`, `ANTHROPIC_API_KEY`, `GMAIL_USER`,
`GMAIL_APP_PASSWORD`, `ALERT_TO_EMAIL`, `REPORT_EMAIL_TO`, plus the
WhatsApp/Twilio/GreenAPI provider keys (only whichever *one* provider
production actually uses is strictly required). `next-app/` additionally
needs `EXPRESS_ORIGIN` set to Express's real reachable URL if not
co-located on `localhost:4000`.

## Ports

8000 (FastAPI, should NOT be exposed outside the host/VPC Express runs
on — see `PRODUCTION_CONFIGURATION_AUDIT.md`), 4000 (Express, the one port
that should be internet/LB-reachable), 5173/3000 are dev-server ports
only — a real deployment serves `web/`'s and `next-app/`'s **production
builds** (static files / Next.js server, not their dev servers) — see
"Frontend deployment" below.

## Health checks

`GET /health` (both Express and FastAPI) — unconditional `{"status":
"ok"}`, suitable as a liveness probe only (confirmed, Phase 7's own
finding, unchanged: this is deliberately NOT a real readiness check).
**For a real readiness/dependency check**, use `GET /api/agent-core/
operations/health` (md-authenticated) — this performs genuine checks
against 6 automation components (Part 9/12) but requires a valid JWT, so
it is not suitable for an unauthenticated load-balancer probe as-is. A
production deployment wanting both would need a new, unauthenticated
"deep health" endpoint — not built this phase (would be new capability,
out of Part 19's fix-only scope).

## Database / data dependencies

No relational database server — data lives in Excel workbooks
(`data/desk*_*/`, `data/stock/`) read directly by pandas at request time
(with a 5-minute in-process cache for some endpoints, e.g. Overview), plus
one SQLite file (`data/permaweld.db`, read-only from the app's
perspective — confirmed no live write path found this session beyond
whatever external process originally populated it). **This means the data
directory itself is a hard deployment dependency** — FastAPI's working
directory (or the absolute paths hardcoded in some loaders, e.g.
`utils/outstanding_loader.py`'s `OUTSTANDING_FILE` constant — confirmed
this session to be an **absolute Windows path**, `C:/Users/rajpu/Desktop/
permaweld_ai/data/...`) must be preserved exactly, or updated, on any
deployment to a different machine/path. **This is a real portability gap,
flagged here, not fixed** — changing it would touch a data-loading module
outside this phase's confirmed-bug-fix scope (Part 19), and every other
loader in this codebase uses relative paths consistently, so this one
constant is the outlier worth a future phase's attention.

## Tally dependencies

Tally (the desktop application, XML API on a local port) has never been
reachable from any of the 9 phases' environments. A real deployment
intending to use the Tally features needs: Tally running and reachable
from wherever FastAPI runs, `data/tally_config.json` populated (confirmed
absent, Phase 1), and the still-unreconciled column-naming mismatch
between `tally_master.py` and `utils/tally_loader.py` (documented since
Phase 1, unchanged) resolved or at least understood before relying on
both paths agreeing.

## Frontend deployment

- `web/`: `npm run build` (Vite) produces static assets — deploy behind
  any static host/CDN or a reverse proxy that also forwards `/api` to
  Express.
- `next-app/`: `npm run build && npm run start` (Next.js's own Node
  server) or a platform-specific adapter — **not exercised in
  production mode this session** (only `next build`'s static/dynamic
  route generation was verified, not `next start` serving traffic).
  Needs `EXPRESS_ORIGIN` set for its rewrite proxy to reach a
  non-localhost Express instance.

## Backend deployment

- **Express**: `npm run build` (tsc) → `node dist/index.js`. Starts the
  cron scheduler on boot — confirmed unchanged.
- **FastAPI**: no production ASGI process manager configured in this
  repo (see `PRODUCTION_CONFIGURATION_AUDIT.md`) — a real deployment needs
  to add one (e.g. multiple uvicorn workers behind a process manager, or a
  platform that manages this itself).

## Rollback strategy

**None exists today, and this phase did not create one.** There is no
deployment tooling, versioned release process, or blue/green mechanism in
this repository — deployment today would be "replace the running
process(es) with a new checkout." A rollback would mean reverting to the
previous checkout/commit and restarting the same way. Recommend
establishing at minimum a tagged-release convention before any real
production deployment, given none exists.

## Explicit non-action

Per strict instructions: nothing was deployed, no production system was
modified, no Tally data was touched, no automatic migration was
performed. This document is planning only.

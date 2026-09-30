# PRODUCTION_CONFIGURATION_AUDIT.md — Part 14

No secret values appear below — key names and configuration shape only.

## Environment variables (`.env`, repo root)

| Key | Purpose | Dev value present? | Production-ready? |
|---|---|---|---|
| `JWT_SECRET`, `JWT_REFRESH_SECRET` | JWT signing | Yes | Must be rotated to strong, unique production values before deploy — never reuse a dev secret |
| `FASTAPI_SHARED_SECRET` | Express↔FastAPI internal auth | Yes | Same — rotate for production |
| `ANTHROPIC_API_KEY` | Claude calls (Tally agent, predictions, RAG) | Yes | Needs a production-scoped key/budget |
| `FASTAPI_URL`, `FASTAPI_PORT`, `SERVER_PORT` | service wiring | Yes (dev ports 8000/4000) | Fine as-is if the production topology keeps FastAPI internal-only behind Express, which this audit found no reason to change |
| `GMAIL_USER`, `GMAIL_APP_PASSWORD` | notification email | Yes | App-password style — should be a dedicated production mailbox, not a personal one |
| `ALERT_TO_EMAIL`, `REPORT_EMAIL_TO` | notification recipients | Yes | Business decision, not technical |
| `WHATSAPP_*`, `TWILIO_*`, `GREENAPI_*` | WhatsApp notification providers (3 alternative integrations) | Yes | Multiple providers configured — confirm which one production should actually use before deploy, to avoid duplicate notifications |

## API URLs

- Express → FastAPI: `FASTAPI_URL` (dev: `http://127.0.0.1:8000` or a
  same-machine port). **Not configured for a multi-host production
  topology** — if FastAPI and Express ever run on separate hosts, this
  needs a real internal DNS name/URL, and the shared-secret header becomes
  the *only* thing standing between the public internet and FastAPI if
  the network boundary isn't also enforced (e.g. a private subnet/firewall
  rule) — recommend FastAPI never be placed on a network reachable from
  outside Express's own host/VPC, regardless of the shared secret.
- `next-app/`'s `EXPRESS_ORIGIN` (rewrite target) — defaults to
  `http://localhost:4000`; must be set to the real Express URL in any
  non-local deployment (see `next.config.ts`).
- `web/`'s Vite proxy target (`vite.config.ts`) — dev-only, Vite's dev
  server is not how `web/` would be served in production (a production
  build is static files, served by something else — see
  `DEPLOYMENT_READINESS.md`).

## CORS

`server/src/index.ts`: `cors({ origin: env.webOrigin, credentials: true
})` — single origin, defaults to the Vite dev URL. **Development-only as
configured.** Production needs `env.webOrigin` (or an extended
allow-list, if both frontends are ever served cross-origin instead of
through a same-origin proxy/reverse-proxy) set to the real production
domain(s). Not fixed this phase — this is a deployment-time configuration
change, not a code defect.

## Cookies

`refresh_token`: `httpOnly: true`, `secure: env.isProd` (correctly
conditional — will require HTTPS in production, which is already handled,
not something to fix), `sameSite: "strict"`, 7-day `maxAge`. **This is
already production-correct as written** — `env.isProd` reads
`NODE_ENV === "production"`, so deploying with `NODE_ENV=production` set
automatically enables `secure`. Confirmed by source read.

## JWT configuration

15-minute access token, 7-day refresh token, HS256, two independent
secrets — already a reasonable production shape, no change identified as
necessary.

## Next.js rewrites

`next-app/next.config.ts` rewrites `/api/:path*` to `EXPRESS_ORIGIN`
(env-overridable, defaults to `http://localhost:4000`). Production-ready
*pattern* — just needs the env var set correctly per environment. No
Express CORS change required by this pattern (by design, confirmed
working this phase).

## Production build configuration

- **Next.js**: `next build` succeeds cleanly (re-verified this phase,
  Part 20) — Turbopack production build, TypeScript strict mode, 0 lint
  errors.
- **Express**: `server/package.json`'s `build` script (`tsc -p .`) compiles
  to `dist/`; `start` runs `node dist/index.js` — a real production path
  exists, not just the `nodemon`+`ts-node` dev setup. Not exercised live
  this session (would require a separate build+run cycle beyond this
  audit's scope), but the script exists and is standard.
- **FastAPI**: dev command is `uvicorn main:app --reload` (or `--port
  8000` as run this session, without `--reload` for a closer-to-production
  smoke test). Production would typically add `--workers N` and drop
  `--reload` — no production ASGI server config (e.g. a process manager,
  gunicorn+uvicorn workers) exists in this repo today. **Gap, documented
  in `DEPLOYMENT_READINESS.md`.**
- **`web/`**: `vite build` (confirmed present in `web/package.json`'s
  scripts from Phase 8's own audit) produces static assets — not
  re-exercised this session, no reason found to suspect it's broken.

## Logging

No structured production log sink exists — `console.log`/`console.error`
(Express), Python `print()` (many business modules, confirmed by output
seen throughout this session's test runs) and FastAPI's own uvicorn
access log are the only logging today. Not a regression — unchanged
since Phase 1. A production deployment should decide where these logs
land (currently: terminal stdout only) — see `OBSERVABILITY_AUDIT.md`.

## Error handling

Consistent with `PHASE9_SECURITY_AUDIT.md`'s findings — no stack traces
leak to clients; Express's generic handler and FastAPI's default handler
both return a message, not a trace.

## Summary — development-only vs. production-ready

| Item | Status |
|---|---|
| JWT secrets, shared secret | Dev values present — **must rotate before production** |
| Cookie flags | Already production-correct (conditional on `NODE_ENV`) |
| CORS origin | **Dev-only, needs a real production value** |
| FastAPI↔Express network boundary | No explicit network isolation configured — relies on shared secret alone; recommend also isolating at the network layer |
| Next.js rewrite target | Env-overridable, just needs setting |
| Production build scripts | Exist for all 3 backend/frontend pieces; FastAPI's production ASGI server config (workers, process manager) is **missing** |
| Structured logging | **Missing** — stdout only |

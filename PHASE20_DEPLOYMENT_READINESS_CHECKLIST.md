# Phase 20, Part C — Production Deployment Readiness Checklist

A practical checklist only. **Nothing in this document was executed or deployed this phase** — no server was started for longer than a brief, already-standard live-verification check, no environment variable was changed, no process manager was configured.

## Required environment variables (confirmed present in the current `.env`, real, non-placeholder)

`JWT_SECRET`, `JWT_REFRESH_SECRET`, `FASTAPI_SHARED_SECRET`, `SERVER_PORT`, `FASTAPI_PORT`, `FASTAPI_URL`, `ANTHROPIC_API_KEY`, `GMAIL_USER`, `GMAIL_APP_PASSWORD`, `ALERT_TO_EMAIL`, `REPORT_EMAIL_TO`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM`, `WHATSAPP_APIKEY`, `WHATSAPP_PHONE`, `WHATSAPP_TO`, `GREENAPI_ID`, `GREENAPI_TOKEN`.

**Not currently set** (confirmed via grep this session), and required for a real production deployment specifically:
- `NODE_ENV=production` — without it, `server/src/config/env.ts`'s CORS resolver falls back to the dev-only `localhost:5173`/`localhost:3000` list, which would reject every real deployed frontend origin.
- `CORS_ALLOWED_ORIGINS` (comma-separated) or the legacy `WEB_ORIGIN` — the real production frontend origin(s). Without either, `resolveCorsOrigins()` returns `false` in production (deny all cross-origin), a safe failure mode but one that will visibly break the deployed app if forgotten.

## Required scheduler behavior

- The Express process must be the **only** one on its host expected to run schedulers (or rely on `schedulerLock.ts`'s same-machine PID guard, which correctly prevents duplicate cron firing on one machine — it does **not** coordinate across multiple hosts; a true multi-server deployment still needs a separate, real distributed lock, unresolved since Phase 10).
- The process must be kept running continuously (a process manager — PM2, systemd, a container restart policy — not a manually-launched terminal session) for the 7am Daily Snapshot job and the hourly Alert Observation job to ever actually fire.

## Data directories that must persist across restarts/redeploys

- `fastapi_service/data/agent_reports/` — **the real, correct location** given the project's own startup convention (see below): Kill Switch state, Safe Action records, activity log, alert lifecycle, and (once it starts existing) daily snapshots.
- `data/desk3_accounts/` (outstanding, billing Excel files), `data/stock/stock_data.xlsx`, `data/sales/` — the real business master data every agent reads.
- `data/quotations/quote_log.json` and `data/quote_counter.json` — the authoritative quotation record store.
- `data/od_settings.json` — overdraft limit configuration.

## Backup-covered directories (confirmed via direct read of `backup_system.py` this session)

- Both `data/agent_reports/` and `fastapi_service/data/agent_reports/` are swept generically for every `*.json` file — no filename allowlist, so `daily_snapshots.json` is automatically covered the moment it exists, no code change needed.
- `DYNAMIC_FILES` (fixed, named paths): `data/quotations/quote_log.json`, `data/quote_counter.json`, `data/cross_desk_notifications.json`.
- `.env`, `credentials.json`, `token.json` are explicitly excluded from every backup sweep (`NEVER_BACKUP_NAMES`) — confirmed, this is correct and must not be changed.
- **Not backed up** (by design, confirmed via reading the module): Approval Engine records — `agent_core/approval/approval_engine.py` is in-memory only, there is genuinely nothing on disk for this category.
- **This phase created no new backup** — Part 21/Part-instruction compliance: no backup was run.

## CORS configuration

See "Required environment variables" above. `next-app`'s own same-origin rewrite proxy means the browser never makes a cross-origin request for `next-app`'s normal traffic regardless of this setting — CORS only matters for any direct, non-proxied client of the Express API.

## Express startup requirements

Start via `npm run dev:api` (dev) or the equivalent production command from the `server/` directory — confirmed this session that `src/index.ts` binds the port and starts all 3 real schedulers inside `app.listen()`'s callback, gated by the PID lock. No manual scheduler-start step is needed or exists.

## FastAPI startup requirements — the one concrete, evidenced action item from this phase

**Must be started with working directory = `fastapi_service/`.** Confirmed this session: the project's own real `package.json` script is `"dev:py": "cd fastapi_service && uvicorn main:app --reload --port 8000"`. Every agent_core JSON store (`daily_snapshots.json`, Kill Switch, Safe Action records, alert lifecycle, activity log) resolves its storage path as `Path("data") / "agent_reports"` **relative to this working directory** — confirmed by reading `daily_snapshot_store.py`, `kill_switch.py`, `alert_lifecycle_store.py`, `alert_acknowledgement_store.py` directly. Starting FastAPI from any other working directory (e.g., the repo root) will silently create a **second, separate, un-merged** set of these files with no error and no warning. **Any production process manager, Docker `CMD`, or systemd `WorkingDirectory` must set this explicitly** rather than relying on whoever runs the command remembering to `cd` first.

## Next.js startup requirements

Standard `next build && next start` (or the dev-mode equivalent already in use). No environment-variable or working-directory sensitivity beyond what's already documented in `next-app`'s own `.env`-reading code (not touched this phase).

## PID lock considerations

`server/.scheduler.lock` (resolved relative to the `server/` package, confirmed via `schedulerLock.ts`'s `path.resolve(__dirname, "../../.scheduler.lock")`) must be on a writable, persistent-enough filesystem for the lifetime of the process — a container filesystem that's wiped on every restart is fine (the lock only needs to exist while the process is alive; a stale lock from a previous container is safely reclaimed on next start, per item 3 of the Scheduler Readiness report).

## Kill Switch considerations

Confirmed currently `active: false` (sends allowed) with a clean toggle history. No action needed before deployment; this is an operational control an MD/authorized role can toggle live via the existing UI, not a deployment-time setting.

## Alert acknowledgement persistence

`agent_core/alerts/alert_acknowledgement_store.py` uses the identical `Path("data") / "agent_reports"` convention — same working-directory requirement as above applies. Confirmed this session: no `alert_acknowledgements.json` file exists yet in either candidate location (no alert has been acknowledged in this environment to date) — this is expected for a pre-production environment, not a defect.

## Alert lifecycle persistence

Same convention; confirmed real data already exists (`fastapi_service/data/agent_reports/alert_lifecycle.json`, 7.5KB) — proof the mechanism works correctly when the process is actually up.

## Snapshot persistence

Same convention; confirmed zero records exist yet anywhere — purely because no deployment has run continuously across a 7am boundary. Will begin accumulating automatically the moment a correctly-configured (cwd=`fastapi_service/`) process runs continuously.

## Quotation data persistence

`data/quotations/quote_log.json` — a fixed, non-relative path already explicitly listed in `backup_system.py`'s `DYNAMIC_FILES`. Confirmed unaffected by the cwd-ambiguity issue above (it uses an absolute path built from `BASE_DIR`, not a relative one) — this store does not share the same risk as the agent_core JSON stores.

## Explicitly not done this phase

No deployment was performed. No environment variable was set or changed. No server was started beyond the same brief, standard live-verification pattern already used in every prior phase (started, checked, torn down within minutes). No backup was created.

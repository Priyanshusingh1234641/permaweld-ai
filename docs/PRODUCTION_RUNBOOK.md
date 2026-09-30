# Permaweld AI — Production Runbook

Phase 44. Written to be executable by another engineer with no prior
context beyond this document and repo access. Every command below was
actually run against this codebase during the Phase 44 audit; none are
speculative.

Three processes make up the system: **FastAPI** (`fastapi_service/`, bound
to `127.0.0.1` only), **Express** (`server/`, the public-facing API,
proxies to FastAPI with an internal shared secret), and the **frontend**
(`next-app/`, Next.js).

---

## 1. Startup

Order matters: FastAPI first, then Express (Express calls FastAPI on
every request), then the frontend.

```bash
# 1. FastAPI (from fastapi_service/)
cd fastapi_service
python -m uvicorn main:app --host 127.0.0.1 --port 8000

# 2. Express (from server/) — separate terminal
cd server
npm run build   # tsc -p .   (or npm run dev for ts-node in development)
npm start        # = set "NODE_ENV=production" && node dist/index.js

# 3. Frontend (from next-app/) — separate terminal
cd next-app
npm run build
npm start
```

`server/src/config/env.ts` and `fastapi_service/core/config.py` both load
`.env` from the repo root at import time and **fail fast** (raise before
serving a single request) if `JWT_SECRET`, `JWT_REFRESH_SECRET`, or
`FASTAPI_SHARED_SECRET` is missing — a missing secret is a startup crash,
not a silently-insecure running service. Confirm the process actually
started by checking `GET /health` (Express: `http://localhost:4000/health`
proxies nothing and always responds if Express is up).

### Production configuration (Remediation R2 / X1 / S1 — read before restarting the live server)

- **`npm start` now explicitly sets `NODE_ENV=production`** (`server/package.json`).
  Previously the documented command was bare `node dist/index.js`, which left
  `NODE_ENV` unset in practice — confirmed live (audit finding R2): the
  currently-running production process was started this way and has
  `env.isProd === false` right now. Setting it correctly activates two
  already-coded but previously-dormant protections:
  - **Cookie `Secure` flag** (`server/src/routes/auth.routes.ts`): becomes
    `true`. The browser will then refuse to send the refresh cookie back
    over plain HTTP.
  - **CORS lockdown** (`server/src/config/env.ts`): with neither
    `CORS_ALLOWED_ORIGINS` nor `WEB_ORIGIN` set (current `.env` has
    neither), production mode denies all cross-origin requests instead of
    falling back to the dev `localhost:5173`/`:3000` allow-list.
  - **BLOCKER — do not restart the live server with the new `npm start`
    until TLS is in front of it.** This deployment has **no TLS/reverse
    proxy anywhere** (confirmed — no nginx/Caddy config, no cert files
    found). If the live process is restarted with `NODE_ENV=production`
    while users reach it over plain HTTP, the now-`Secure` cookie will stop
    being sent by the browser and **login/session-refresh will break for
    every real user**, with no error surfaced server-side. Verified safe
    in isolation only: a throwaway instance on a spare port
    (`SERVER_PORT=4999 npm start`) was started, confirmed
    `NODE_ENV=production` was active and the CORS-lockdown warning fired
    correctly, then killed — the real live process (its own PID) was never
    touched. Restarting the real process requires either (a) TLS
    configured first, or (b) explicit approval to accept a login outage
    during a coordinated restart window. Do not do this without the user's
    sign-off.
- **Express now binds to `127.0.0.1` only by default** (`server/src/index.ts`,
  `server/src/config/env.ts`'s new `serverBindHost`, default `127.0.0.1`,
  overridable via `BIND_HOST`). Previously `app.listen(port)` bound to
  every interface (`0.0.0.0`), reachable from the LAN with no TLS (audit
  finding X1). Confirmed safe to change: `next-app` is Express's only real
  client and always reaches it via `EXPRESS_ORIGIN` defaulting to
  `http://localhost:4000` (`next-app/next.config.ts`; confirmed unset in
  `.env`) — same machine, same as before. Verified live: after rebuilding,
  a throwaway instance (`SERVER_PORT=4999 npm start`) bound to
  `127.0.0.1:4999`, confirmed via `Get-NetTCPConnection`, then killed.
  **This change is safe to apply on the next real restart independently of
  the TLS blocker above** — it does not touch cookies or CORS.
- **next-app's own bind** (`next start`, port 3000, all interfaces by
  default) was deliberately left unchanged — unlike Express, real LAN users
  may depend on reaching the dashboard directly at `next-app`'s port, and
  there is no evidence either way. This is an open question for the site
  operator, not something this remediation silently decided.

## 2. Shutdown

Standard `SIGINT`/`SIGTERM` (Ctrl+C, or your process manager's stop
signal) to each process. No process here holds an exclusive lock other
than the scheduler lock file described in §4 — that lock is released on
clean shutdown and safely reclaimed if the holding PID is gone (see §4).

## 3. Health Checks

| Endpoint | Meaning | Auth |
|---|---|---|
| `GET /health` (both Express `:4000` and FastAPI `:8000`, direct) | **LIVE** — process is up. Always `{"status":"ok"}`. Never fails. | None |
| `GET /health/ready` (FastAPI `:8000`, direct) | **READY / DEGRADED / DEPENDENCY_UNAVAILABLE** | None |

`/health/ready` response shape:

```json
{
  "status": "READY",
  "checks": {
    "customer_identity": {"status": "ok", "detail": null},
    "action_center":     {"status": "ok", "detail": null},
    "approval":          {"status": "ok", "detail": null},
    "rate_limiter":      {"status": "ok", "detail": null},
    "claude":            {"status": "ok", "detail": null},
    "tally":             {"status": "not_probed", "detail": "..."}
  }
}
```

- **READY** (HTTP 200): every core deterministic dependency (Customer
  Identity, Action Center, Approval, Rate Limiter) constructs cleanly, and
  Claude is configured.
- **DEGRADED** (HTTP 200): core is fine, but `ANTHROPIC_API_KEY` is unset —
  the AI assistant answers "temporarily unavailable"; every deterministic
  Business Intelligence feature keeps working normally. This is an
  expected, safe state, not an incident.
- **DEPENDENCY_UNAVAILABLE** (HTTP 503): a core dependency itself failed to
  construct. This is a real incident — see §8.

### Automated periodic monitoring (Production Readiness Remediation, Step 5)

`health_monitor.py` polls the endpoints above (plus a plain TCP connect to
`next-app`'s port 3000, which has no dedicated infra health endpoint of its
own) every 5 minutes via Windows Scheduled Task **"PermaweldHealthCheck"**
(`setup_health_monitor_scheduler.bat` registers it — same current-user,
no-elevation-required pattern as `PermaweldDailyBackup`, see §7). It reuses
the existing endpoints above — no new health endpoint was added.

- **Alerts only on a state change** (healthy→down, or down→recovered), via
  `logs/health_monitor_state.json` — not on every single poll during an
  ongoing outage. This reuses `alerts/alert_agent.py`'s existing Gmail-SMTP
  `AlertAgent.send_email()` (the same infrastructure already used for
  business alerts like payment-overdue) — no new alerting channel was
  built.
- Log: `logs/health_monitor_log.txt`.
- Verify the task: `schtasks /query /tn "PermaweldHealthCheck" /v /fo LIST`.
- **Simulated-failure verification**: `tests/test_health_monitor.py` (14
  tests) exercises every check function and the full `main()` alert
  pipeline against guaranteed-unreachable ports/hosts — never the real
  Express/FastAPI/next-app processes — with the email function mocked, and
  proves an outage is detected, alerts exactly once, then alerts exactly
  once more on recovery, with no further alerts while state is unchanged.
  Live-verified separately: a dry run (`send_email_fn` mocked) against the
  real running services confirmed all 4 report healthy; the scheduled task
  was then triggered for real (`schtasks /run`, `Last Result: 0`) and
  correctly sent **no** alert, since real state was unchanged from the dry
  run's baseline — proving the anti-duplicate-alert logic also holds in
  the real, unattended, scheduled-task invocation path, not only in tests.

Tally is deliberately **not** probed by `/health/ready` (a live check on
every poll would itself be an unwanted live Tally connection). Check real
Tally connectivity with `GET /tally/status` instead (proxied via Express
at `GET /api/tally/status`, or FastAPI directly).

## 4. Startup/Shutdown Edge Cases

- **Duplicate scheduler**: `server/src/services/schedulerLock.ts`'s
  `acquireSchedulerLock()` writes the current PID to a lock file and
  refuses to acquire if a *live* PID already holds it. A second Express
  instance started against the same lock file will not double-run the
  scheduler.
- **Stale lock**: if the PID in the lock file is no longer running (a
  previous crash), `acquireSchedulerLock()` reclaims it automatically —
  confirmed by `server/tests/services.schedulerLock.test.ts`.
- **Port conflict**: handled by the OS/runtime (`EADDRINUSE`) — the
  process fails to start rather than silently running on a different port.
  Check the port is free (`netstat -ano | findstr :4000` /
  `:8000` / `:3000` on Windows) before starting.

## 5. Claude (AI Assistant) Outage

The AI assistant (`POST /api/ai/chat`) is designed to degrade, never to
break the rest of the app:

- Missing `ANTHROPIC_API_KEY`, a Claude API failure, a timeout, or any
  unexpected exception all resolve to the same safe response:
  `{"status": "unavailable", "answer": "AI assistant is temporarily
  unavailable. Existing business intelligence remains available."}` — this
  function (`agent_core.llm.service.ask_business_question`) never raises.
- **Operational kill switch for AI specifically**: unset or invalidate
  `ANTHROPIC_API_KEY` in `.env` and restart FastAPI. `get_llm_config()`
  re-reads the environment on every call (no caching), so this takes
  effect immediately on restart with no other state to reset. Every
  deterministic BI endpoint (Sales, Outstanding, Stock, Command Center,
  Action Center, Customer Identity, etc.) is completely unaffected — none
  of them import or depend on `agent_core.llm`.
- Check current AI operational health: `GET /api/ai/telemetry` (md role
  only) — aggregate counts only (`total_requests`,
  `successful_requests`, `unavailable_requests`, `limited_requests`,
  `avg_duration_ms`, token totals). Never a prompt or an answer. Resets on
  FastAPI restart (in-memory only, by design).

## 6. Tally Outage / Unavailability

Tally integration never blocks core operation:

- `GET /tally/status` (`is_tally_running()`) has a 3-second timeout and
  returns `{"connected": false, ...}` on any failure — never raises.
- No code path fabricates Tally data when Tally is unreachable; Tally
  data-quality endpoints report `NOT_AVAILABLE`/`LIMITED` explicitly.
- `/health/ready` never depends on Tally (see §3) — a down Tally instance
  cannot make the app `DEPENDENCY_UNAVAILABLE`.

## 7. Backup

**Automated schedule (Production Readiness Remediation, fixes audit
finding E2 — this task was documented but never actually registered):**
a Windows Scheduled Task named `PermaweldDailyBackup` runs
`backup_system.py` (via the project's own `.venv` Python, by full path —
not a bare `python` that depends on PATH resolution) daily at 23:00, as
the current user (registered without `/ru SYSTEM` so it needs no stored
credential — it runs while that user has an active Windows session; see
`setup_backup_scheduler.bat`'s own top-of-file comment for the tradeoff
and how to change it if unattended/logged-out execution is later
approved). Verify registration and history at any time:

```powershell
schtasks /query /tn "PermaweldDailyBackup" /v /fo LIST
```

**Manual trigger** (same underlying function either way):

```bash
python -c "import backup_system; print(backup_system.run_backup('manual'))"
```

- Copies the Excel business files (`BACKUP_FILES`), all JSON files under
  `data/agent_reports` (both the repo-root and `fastapi_service/` copies),
  `data/customer_identity/` (the Customer Identity canonical store),
  `data/learning_observations/`, `data/model_registry/` (Phase 44 —
  these last three were added this phase; previously excluded — see
  `PHASE44_PRODUCTION_READINESS_REPORT.md` §Fixes), and the fixed-path
  dynamic files (quotation log, quote counter, cross-desk notifications)
  into a new timestamped zip under `backups/`.
- **Integrity-verified before being trusted** (fixes audit finding
  D4/E3): after the zip is created, `zipfile.testzip()` reads every
  member's CRC; a corrupt member marks the whole backup `partial`/failed
  rather than silently reporting success.
- **Copied to a second, separate disk** (fixes audit finding E3 — backups
  previously lived only on the same disk as the source data they
  protect): `D:\PermaweldBackups\` on this machine. If that disk is ever
  unavailable, the primary backup on `backups/` still succeeds — the
  secondary copy degrades to a logged warning, never a hard failure.
- Writes `manifest.json` inside the zip: `included`, `skipped_not_found`,
  `failed`, and `excluded_by_design` (secrets, generated PDFs, in-memory-
  only Approval Engine state).
- `.env`, `credentials.json`, `token.json` are never backed up
  (`NEVER_BACKUP_NAMES`), by design.
- **Retention is calendar-based** (fixes audit finding E4 — previously
  "keep the most recent 30 runs," which a burst of test/audit backups
  could empty out well before 30 real calendar days passed): anything
  older than 30 days is removed from both `backups/` and
  `D:\PermaweldBackups\` after every run.
- Additive only: never touches a source data file. Safe to run at any
  time, including against a live production instance.

## 8. Restore

**`backup_system.restore_backup(zip_path)` writes directly back into the
real application data paths by default.** Do not run it without
`dest_dir` unless you intend to actually overwrite current production
data with that backup's contents.

**Safe restore test (Production Readiness Remediation — proves a backup
is genuinely restorable without touching live data, fixing the "never
verified restorable" half of audit finding D4/E3):**

```python
import backup_system
result = backup_system.restore_backup(
    r"backups\<some backup>.zip",
    dest_dir=r"C:\Users\<you>\AppData\Local\Temp\permaweld_restore_test",
)
print(result["status"], len(result["restored"]), result["failed"])
```

`dest_dir` redirects every single write this function makes (every
`BACKUP_FILES` entry, every `AGENT_REPORTS_DIRS` store, every
`DYNAMIC_FILES` entry) into that directory instead of the real app paths
— the real restore procedure below is completely unaffected by this
parameter's existence; omitting it preserves the exact original,
real-path behavior.

**Real restore procedure** (when `dest_dir` is omitted):

1. Stop Express and FastAPI (avoid a partial read during the restore
   window).
2. Confirm you have the right zip: `python -c "import backup_system;
   print(backup_system.list_backups())"`.
3. **Dry-run first, in isolation** (verifies the archive is intact and
   readable without touching production):
   ```python
   import tempfile, zipfile, json, os
   with tempfile.TemporaryDirectory() as tmp:
       with zipfile.ZipFile(r"<zip_path>") as zf:
           zf.extractall(tmp)
       print(json.load(open(os.path.join(tmp, "manifest.json"))))
   ```
4. When ready to actually restore:
   ```python
   import backup_system
   result = backup_system.restore_backup(r"<zip_path>")
   print(result["status"], result["restored"], result["failed"])
   ```
5. Restart FastAPI and Express.
6. Verify via `/health/ready` (expect `READY`) and spot-check a known
   record (e.g. a specific customer in Customer Identity, a known sales
   total) against what the restored backup's timestamp should contain.

## 9. Kill Switch (Automation)

`agent_core.operations.kill_switch.AutomationKillSwitch` gates automated
**workflow** triggers (Action Center automation, safe-action execution,
the orchestrator) — separate from the AI-assistant kill switch in §5.
Status: `GET /api/agent-core/operations/status` includes
`kill_switch.active`. Activate/deactivate via the existing MD-only
automation endpoints; both are logged with username, role, and reason.
Deterministic BI and manual (human-initiated) actions are unaffected by
this switch either way.

## 10. Log Inspection

- FastAPI/Express application logs: stdout/stderr of each process
  (redirect to a file under your process manager if not already).
- Backup activity: `logs/backup_log.txt` (plain text, timestamped; console
  output uses `errors="replace"` for any character the host console
  encoding can't represent — see Phase 44 fix in `backup_system.py`).
- AI assistant operational telemetry: `GET /api/ai/telemetry` (aggregate
  only, in-memory, resets on restart — not a persisted log).
- **Never** logged anywhere, by design: `ANTHROPIC_API_KEY`,
  `FASTAPI_SHARED_SECRET`, `JWT_SECRET`/`JWT_REFRESH_SECRET`, any
  `Authorization`/`x-internal-secret` header value, full AI prompts or
  answers, raw business datasets. `server/src/middleware/errorHandler.ts`
  explicitly logs only `err.message` + a 3-line stack excerpt, never the
  raw Axios error object (which would otherwise include outgoing request
  headers).

## 11. Common Errors and Recovery

| Symptom | Likely cause | Recovery |
|---|---|---|
| FastAPI won't start: `RuntimeError: Missing required env var: FASTAPI_SHARED_SECRET` | `.env` missing or that var unset | Set `FASTAPI_SHARED_SECRET` in `.env` (must match the value Express's `env.ts` requires for the same variable) and restart. |
| Express won't start: `Missing required env var: JWT_SECRET` (or `JWT_REFRESH_SECRET`/`FASTAPI_SHARED_SECRET`) | `.env` missing or that var unset | Set the var in `.env`, restart. |
| `GET /health/ready` returns 503 `DEPENDENCY_UNAVAILABLE` | A core store (Customer Identity / Action Center / Approval / Rate Limiter) failed to construct — check the `detail` field per check | Read the FastAPI process log for the exception; likely a corrupted JSON store file or a filesystem permission issue on `data/`. |
| `POST /api/ai/chat` always returns `status: "unavailable"` | `ANTHROPIC_API_KEY` unset/invalid, or Claude API outage | Check `GET /api/ai/telemetry`'s `unavailable_requests` trend; verify the key in `.env`; this is a safe degraded state, not an incident requiring immediate action — core BI is unaffected. |
| `429` from `/api/ai/chat`, action-center execute, or approval execute | Per-user rate limiter tripped (safety-net throttle, not a bug) | Expected under burst load from one user; wait for the window to reset (60s). |
| Any Express route returns `401 Unauthorized` | Missing/expired/invalid JWT | Re-authenticate (`POST /api/auth/login`); tokens are short-lived by design. |
| Any Express route returns `403` | Authenticated but wrong role for that route | Confirm the user's role matches the route's requirement (`requireRole`/`requireMd`) — this is correct behavior, not a bug. |
| CORS errors in the browser console in production | `CORS_ALLOWED_ORIGINS` (or legacy `WEB_ORIGIN`) not set to the real deployed frontend origin | Set `CORS_ALLOWED_ORIGINS` in `.env` to the exact origin(s), comma-separated, restart Express. |

## 12. Environment Variable Checklist

Set in `.env` at the repo root (never committed — confirmed `.gitignore`d;
never printed by any endpoint or log line):

**Required — process fails to start without these:**
- `JWT_SECRET`, `JWT_REFRESH_SECRET` — Express auth token signing.
- `FASTAPI_SHARED_SECRET` — Express↔FastAPI internal auth (must match on
  both sides; both now fail fast if unset — Phase 44 fix on the FastAPI
  side, see the readiness report).

**Required for the AI assistant to be available (its absence is a safe
DEGRADED state, not a startup failure):**
- `ANTHROPIC_API_KEY`

**Optional, with safe defaults:**
- `ANTHROPIC_MODEL` (default `claude-sonnet-5`), `ANTHROPIC_MAX_TOKENS`
  (default 1500), `AI_CHAT_MAX_TOOL_CALLS` (default 6),
  `AI_CHAT_TIMEOUT_SECONDS` (default 30), `AI_CHAT_MAX_RETRIES`
  (default 2).
- `CORS_ALLOWED_ORIGINS` (comma-separated) — falls back to legacy
  `WEB_ORIGIN`, then localhost-only outside production, then deny-all in
  production if neither is set.
- `FASTAPI_URL` (default `http://127.0.0.1:8000`), `SERVER_PORT` (default
  4000), `FASTAPI_PORT`.
- `BIND_HOST` (default `127.0.0.1`) — Express's network bind address. Leave
  at the default unless a reviewed, deliberate reason to expose Express
  directly to the LAN exists (see §1's Remediation note) — and never set it
  to `0.0.0.0` without the TLS layer §1/S1 requires first.
- Integrations not required for core operation: `GMAIL_APP_PASSWORD`,
  `GMAIL_USER`, `ALERT_TO_EMAIL`, `REPORT_EMAIL_TO`, `WHATSAPP_*`,
  `TWILIO_*`, `GREENAPI_*` — each integration degrades independently if
  its own vars are unset; none of these block startup.

**Never set from an untrusted source, never logged, never bundled into
the frontend build** (confirmed for the current `next-app` build — grep of
`.next/static` for `ANTHROPIC_API_KEY`/`FASTAPI_SHARED_SECRET` returns no
matches): all of the above secrets.

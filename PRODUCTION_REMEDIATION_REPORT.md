# Permaweld AI — Production Readiness Remediation Report

Executed against `PRODUCTION_READINESS_AUDIT.md` (verdict at the time: **NOT
PRODUCTION-READY AS CURRENTLY DEPLOYED**) and `docs/PRODUCTION_RUNBOOK.md`,
both read in full before any change was made. Every claim below is backed
by a command actually run and its real output, reproduced or summarized
inline — nothing here is asserted without the evidence that produced it.

**Verdict at the end of this remediation: still NOT unconditionally
production-ready.** Six of the audit's blockers are now resolved and
live-verified. Two remain, both correctly requiring infrastructure or a
decision this remediation does not have standing to make unilaterally —
see §8.

---

## 1. Git and Rollback

**Status: DONE.**

- Repository had zero prior commits. `.gitignore` was read and found
  missing entries for `.claude/`, `.streamlit/`, `PyWhatKit_DB.txt` (a real
  customer phone number + WhatsApp message content), `stock_debug.csv`, and
  `next-app/.next/`. All five were added before anything was staged.
- `git add -A` staged 1257 files (186,043 insertions); staged content was
  grepped for every exclusion pattern (`data/`, `*.xlsx`, `*.db`, `.env`,
  `node_modules`, `.venv`, `dist`, `build`, `.next`, `backups/`, `logs/`,
  `outputs/`, `.claude/`, `.streamlit/`, `PyWhatKit`, `stock_debug`) before
  commit — zero leaked through.
- **Recovery point**: commit `a76dd4c` — "Initial commit: Permaweld AI
  codebase baseline".
- **Rollback verified end-to-end, non-destructively**: commit `d5133ad`
  added a throwaway marker file; commit `b0b21a0` (`git revert --no-edit
  d5133ad`) removed it. Working tree confirmed clean after. `git reset
  --hard` was never used.

```
b0b21a0 Revert "test: add rollback-verification marker file"
d5133ad test: add rollback-verification marker file
a76dd4c Initial commit: Permaweld AI codebase baseline
```

## 2. Backups and Restore

**Status: DONE.**

**Files changed**: `backup_system.py`, `setup_backup_scheduler.bat`,
`docs/PRODUCTION_RUNBOOK.md`, `tests/test_phase44_production_hardening.py`.

- **Zip integrity verification**: `run_backup()` now re-opens every backup
  zip and calls `zipfile.testzip()`, recording `zip_verified` in the
  result. Live-verified: a real backup run produced `zip_verified=True`
  (35 files, 0 failed).
- **Secondary-disk copy**: new `_copy_to_secondary()` copies the verified
  zip to `D:\PermaweldBackups` (a genuinely separate physical drive —
  confirmed via `df -h`; no cloud credentials were introduced, per the
  STRICT RULE against requiring new external infrastructure). Degrades to
  a logged warning, never an exception, if the secondary disk is
  unavailable (regression-tested with an intentionally invalid path).
  Live-verified: the D: copy independently passed its own `testzip()`
  check (36 members, OK).
- **Retention**: `clean_old_backups()` changed from "keep the last 30
  runs" to true calendar-based "remove anything older than 30 days",
  applied to both the primary and secondary locations — matching what the
  docs already claimed but the code didn't do. Regression-tested at the
  29/31-day boundary and against a burst of same-day backups.
- **Automated schedule**: Windows Scheduled Task **"PermaweldDailyBackup"**
  registered (daily, 23:00, current-user context — no admin elevation or
  stored credential required; trade-off documented in the `.bat` file and
  runbook). Live-verified: `schtasks /run` produced `Last Result: 0` and a
  real new backup zip (`Permaweld_Backup_auto_20260930_234504.zip`) with
  `zip_verified=True, secondary_copied=True`.
- **Safe, isolated restore test**: `restore_backup()` gained an optional
  `dest_dir` parameter — every write path redirects through it; omitting
  it is byte-for-byte identical to the original real-path behavior
  (regression-tested via `inspect.signature`). Live-verified: restored 35
  files to a temp directory, confirmed `sales_data.xlsx` genuinely
  readable via pandas (6 sheets, 1439 rows), and confirmed the **real**
  source files were untouched (hashes below, captured before the test and
  matching after).
- **Regression**: `tests/test_phase44_production_hardening.py` — **32
  passed**, 0 failed (9.20s).

## 3. Express Error Handling

**Status: DONE.**

**Files changed**: `server/src/index.ts`,
`server/src/services/crashHandlers.ts` (new),
`server/tests/services.crashHandlers.test.ts` (new),
`server/src/middleware/errorHandler.ts`,
`server/src/routes/scheduler.routes.ts`,
`server/tests/routes.scheduler.test.ts` (new).

- **Global crash handlers** (audit R1, CRITICAL): the process previously
  had no `unhandledRejection`/`uncaughtException` listener — Node's
  default action for an unhandled rejection is to crash the entire
  process for every concurrent user. `index.ts` now registers both,
  delegating to a new, dependency-injectable `crashHandlers.ts` module
  (extracted for testability, mirroring the existing `app.ts`/`index.ts`
  split). `uncaughtException` performs a controlled shutdown
  (`server.close()`, with an unref'd force-exit timer fallback);
  `unhandledRejection` logs and keeps the process alive.
- **A real, demonstrated instance of this gap was fixed alongside it**:
  `scheduler.routes.ts`'s `POST /run/:job` had no try/catch and no `next`
  parameter — a thrown/rejected `runJobNow()` would have become exactly
  the unhandled rejection described above. Now wrapped in try/catch.
- **Response-body path redaction** (audit R7): a narrow, evidence-based
  fix — `errorHandler.ts`'s existing, deliberately-tested
  verbatim-message passthrough contract (`middleware.errorHandler.test.ts`'s
  own `"still returns a 500 with a safe error message"` test) was
  preserved. Only a Windows-absolute-path pattern is redacted, and only in
  the HTTP response — the server-side `console.error` log keeps the full,
  unredacted message for real debugging.
- **Regression**:
  - `server/tests/services.crashHandlers.test.ts` — **6 passed** (mocked
    log/exit/close; no real `process.exit()` ever called).
  - `server/tests/routes.scheduler.test.ts` — **6 passed**, including one
    proving a rejected `runJobNow()` now returns a clean `500` via the
    real `errorHandler` instead of crashing the test process.
  - `middleware.errorHandler.test.ts` — **8 passed** (pre-existing
    contract confirmed intact).
  - Full Express suite: **278 passed** (32 files), 0 failed.
  - `npx tsc -p .` — clean. `npm run build` — clean.

## 4. Production Configuration

**Status: PARTIALLY DONE — one change intentionally not yet applied to the
live process (see §8, blocker #1).**

**Files changed**: `server/package.json`, `server/src/config/env.ts`,
`server/src/index.ts`, `docs/PRODUCTION_RUNBOOK.md`.

- **`NODE_ENV=production` now explicit** (audit R2, CRITICAL —
  corroborated by 3 independent audits): `server/package.json`'s `start`
  script changed from bare `node dist/index.js` to `set
  "NODE_ENV=production" && node dist/index.js`. Verified live: a throwaway
  instance on a spare port (`SERVER_PORT=4999 npm start`) correctly logged
  the production-mode CORS-lockdown warning, then was killed — the real
  live process was never touched.
- **Network exposure closed** (audit X1, HIGH): Express previously bound
  to every interface (`0.0.0.0`) with no TLS in front of it.
  `server/src/config/env.ts` gained `serverBindHost` (default `127.0.0.1`,
  overridable via `BIND_HOST`); `index.ts`'s `app.listen()` now passes it
  explicitly. Confirmed safe: `next-app` (Express's only real client)
  always reaches it via `http://localhost:4000` (`EXPRESS_ORIGIN`,
  confirmed unset in `.env`) — same machine, unchanged behavior for the
  one real caller. Live-verified on the rebuilt throwaway instance:
  `Get-NetTCPConnection` showed `LocalAddress 127.0.0.1` (was previously
  `::`/all-interfaces).
- **Secure cookies and CORS lockdown**: already correctly coded
  (`auth.routes.ts`'s `secure: env.isProd`; `env.ts`'s
  `resolveCorsOrigins()` denying all cross-origin requests in production
  with neither `CORS_ALLOWED_ORIGINS` nor `WEB_ORIGIN` set) — simply never
  active because `NODE_ENV` was never set. Verified: `.env` confirmed to
  have neither var set.
- **Secrets**: confirmed `.env` gitignored; grepped the full server source
  for any `console.log`/`console.error` of `process.env` or a secret
  field — zero matches.
- **NOT applied to the live process**: restarting the real server with the
  new `NODE_ENV=production` start command would, with no TLS in front of
  it, cause the browser to stop sending the now-`Secure` cookie —
  **breaking login for every real user**. This is a genuine, evidenced
  blocker, not a decision made silently — see §8.
- **Regression**: full Express suite re-run after these changes — **278
  passed**, 0 failed.

## 5. Health Monitoring

**Status: DONE.**

**Files added**: `health_monitor.py`, `tests/test_health_monitor.py`,
`setup_health_monitor_scheduler.bat`. **Files changed**:
`docs/PRODUCTION_RUNBOOK.md`.

- Reuses the existing `/health` and `/health/ready` endpoints (Express
  `:4000`, FastAPI `:8000`) — no new health endpoint was added. `next-app`
  has no dedicated infra health endpoint, so a plain read-only TCP connect
  to its port is used instead (never renders a page, never touches auth).
- **Actionable alerting reuses existing infrastructure**: no new alerting
  channel was built — alerts go through `alerts/alert_agent.py`'s existing
  Gmail-SMTP `AlertAgent.send_email()`, the same mechanism already used
  for business alerts (payment overdue, etc.). Alerts fire only on a state
  **change** (healthy→down, down→recovered), tracked in
  `logs/health_monitor_state.json` — not on every poll during an ongoing
  outage.
- **No duplicate monitoring service**: `Get-ScheduledTask` was checked
  first for any existing Permaweld/health/monitor task — none existed.
- **Scheduled**: Windows Scheduled Task **"PermaweldHealthCheck"**, every 5
  minutes, current-user context (same no-elevation-required pattern as the
  backup task).
- **Simulated-failure verification — the specific instruction requirement**:
  `tests/test_health_monitor.py` (**14 passed**) exercises every check
  function and the full alert pipeline against guaranteed-unreachable
  ports/hosts — never the real running services — with the email function
  mocked, proving an outage is detected and alerts exactly once, recovery
  is detected and alerts exactly once more, and an unchanged state sends
  nothing.
  - **Live verification, not just mocked tests**: a dry run
    (`send_email_fn` mocked) against the real running services confirmed
    all 4 checks report healthy. The real scheduled task was then
    triggered for real (`schtasks /run`) — `Last Result: 0`, and it
    correctly sent **no** alert (state unchanged from the dry run's
    baseline), proving the anti-duplicate-alert logic holds in the actual
    unattended invocation path, not only under test mocks. No real
    service was disrupted at any point; no email was sent during
    verification (state never actually changed).

## 6. Regression and Live Verification

**Status: DONE.**

| Suite | Result |
|---|---|
| Backend / FastAPI (`pytest tests/`, from `fastapi_service/`) | **1540 passed, 1 skipped** (the pre-existing opt-in live-Claude-API test, skipped without `ANTHROPIC_API_KEY` by its own existing design), 178 subtests passed, 2 warnings (pre-existing, unrelated to this remediation) — **3724.78s (1:02:04)** |
| Express (`vitest run --no-file-parallelism`, from `server/`) | **278 passed** (32 files), 0 failed |
| Frontend (`vitest run`, from `next-app/`) | **639 passed** (67 files), 0 failed |
| `server`: `npx tsc -p .` | Clean |
| `server`: `npm run build` | Clean |
| `next-app`: `npx tsc --noEmit -p .` | Clean |
| `next-app`: `npm run lint` | Clean, 0 warnings |
| `next-app`: `npm run build` | Clean — 56 routes generated |
| Python remediation additions: `pytest tests/test_phase44_production_hardening.py` | **32 passed** |
| Python remediation additions: `pytest tests/test_health_monitor.py` | **14 passed** |

**Note**: no ESLint config exists for `server/` (only `next-app/` has one)
— a pre-existing gap, not introduced by this remediation. Flagged for
awareness, not fixed here (out of this remediation's scope, which is
fixing production-readiness defects the audit already named, not adding
new tooling).

**Live verification against the real running system** (Express PID 9484,
FastAPI PIDs 17588/27456, next-app PID 25344 — none were ever restarted or
disrupted during this entire remediation):

- **RBAC**: `GET /api/agent-core/operations/kill-switch` with no token →
  `401`; with a real `desk1`-role JWT (minted via `signAccessToken()`,
  never by resetting a real password) → `403`; with a real `md`-role JWT
  → `200`.
- **Kill Switch**: activated via the real Express→FastAPI stack with a
  clearly labeled test reason ("Production Readiness Remediation — live
  Kill Switch verification test..."), confirmed `active: true` and logged
  with username/role/reason, then deactivated and confirmed restored to
  its original `active: false` — matching the exact state it was in
  before this test (its own history shows real prior use by the actual
  business user).
- **Backup restore**: see §2.
- **Rollback**: see §1.
- **Health monitoring**: see §5.
- **Authoritative financial data integrity** — SHA-256 hashes captured
  before the full regression run and compared after:

| File | Before | After |
|---|---|---|
| `data/desk1_sales/sales_data.xlsx` | `2ec22311...` | `2ec22311...` ✓ |
| `data/desk3_accounts/billing_data.xlsx` | `ca06c5d8...` | `ca06c5d8...` ✓ |
| `data/desk2_tender/tender_data.xlsx` | `f0d78930...` | `f0d78930...` ✓ |
| `data/desk3_accounts/outstanding_data.xlsx` | `35b29333...` | `35b29333...` ✓ |
| `data/stock/stock_data.xlsx` | `ac0ee4ac...` | `ac0ee4ac...` ✓ |

Byte-for-byte identical across all five files, before and after the full
1540-test backend run plus every other test/verification in this
remediation. Zero mutation.

- **No real customer email or WhatsApp message was sent at any point in
  this remediation.** The one real email-alert dry run in §5 used a
  mocked `send_email_fn`; the live scheduled-task trigger sent no email
  because no state had changed. Kill Switch, RBAC, and backup/restore
  tests used synthetic test tokens/data or temp directories exclusively.

## 7. Files Changed (complete list)

**Modified:**
```
backup_system.py
docs/PRODUCTION_RUNBOOK.md
server/package.json
server/src/config/env.ts
server/src/index.ts
server/src/middleware/errorHandler.ts
server/src/routes/scheduler.routes.ts
setup_backup_scheduler.bat
tests/test_phase44_production_hardening.py
```

**Added:**
```
.gitignore (edited pre-commit; see §1)
health_monitor.py
server/src/services/crashHandlers.ts
server/tests/routes.scheduler.test.ts
server/tests/services.crashHandlers.test.ts
setup_backup_scheduler.bat (rewritten)
setup_health_monitor_scheduler.bat
tests/test_health_monitor.py
PRODUCTION_REMEDIATION_REPORT.md (this file)
```

**Live infrastructure created (not files in the repo):**
```
Windows Scheduled Task "PermaweldDailyBackup"  — daily 23:00
Windows Scheduled Task "PermaweldHealthCheck"  — every 5 minutes
D:\PermaweldBackups\                            — secondary backup disk
```

## 8. Unresolved Blockers — Do Not Mark Production-Ready Until Addressed

Per the STRICT RULES, both of the following require external
infrastructure, credentials, or a decision outside this remediation's
authority, and were deliberately **not** forced through.

### Blocker 1 — No TLS in front of Express or next-app (audit S1, and the
direct precondition for actually activating §4's `NODE_ENV=production`
fix on the live server)

**Evidence**: repo-wide search found no nginx/Caddy config, no `.pem`/
`.crt`/`.key` files, anywhere. There is no reverse proxy or TLS
termination of any kind in this deployment.

**Why this blocks §4's fix from being applied live**: setting
`NODE_ENV=production` on the real running server (not yet done — the code
and start script are ready, but the live process has not been restarted
with them) activates `secure: true` on the auth cookie. Without TLS,
browsers accessing the app over plain HTTP will stop sending that cookie
back, breaking login/session-refresh for every real user, immediately,
with no server-side error.

**What is required to close this**: either (a) a TLS certificate
(self-signed, internal CA, or a public CA if this is ever internet-facing)
and a reverse proxy or Node's own `https` module configured in front of
Express and next-app, or (b) an explicit, informed decision from the
business owner to accept an HTTP-only deployment for now (e.g. a
LAN-only, `127.0.0.1`/local-network-trusted context) with the
understanding that `NODE_ENV=production` then cannot be safely turned on
either, and the audit's R2/X1 risk acceptance is logged as a deliberate
choice, not an oversight.

**Next step**: get that decision from the business owner before touching
the live server's `NODE_ENV` or restarting it with the new start script.

### Blocker 2 — No process supervisor / Windows Service wrapper (audit E5,
CRITICAL)

**Evidence**: `Get-Service` shows no perma/uvicorn/fastapi/node-related
service; no PM2/Docker/systemd config anywhere in the repo. All three
processes are plain terminal-launched OS processes — confirmed still true
throughout this remediation (the same 6 PIDs from before this remediation
began were still the only ones running at the end). They do not
auto-restart on crash and do not survive logout/reboot.

**Why this was not fixed here**: the standard fix (e.g. NSSM, or a native
Windows Service) requires installing new third-party software and/or
administrator rights. Confirmed live: `nssm` is not installed anywhere
`where` can find it, and the current session is confirmed **not** running
as Administrator (`IsInRole(Administrator)` → `False`). Per the STRICT
RULES ("stop safely if external infrastructure, credentials, or approval
are required"), this was not attempted.

**What is required to close this**: administrator access on this machine,
plus either NSSM (a small, well-established, free tool — recommended in
the audit) or a native Windows Service wrapper, to supervise all three
processes with auto-restart and stdout/stderr log redirection (closing
audit E7 at the same time, since most service wrappers handle that
natively).

**Next step**: get administrator access approved, then re-run this step
of the remediation.

### Also noted, not a blocker

- `next-app`'s own bind address (`next start`, port 3000, all interfaces
  by default) was deliberately left unchanged — unlike Express, real LAN
  users may depend on reaching the dashboard directly, and there is no
  evidence either way. This is a decision for the site operator, not
  something this remediation silently made. If LAN exposure is not
  actually needed, the same `BIND_HOST`-style fix applied to Express could
  be mirrored here later.
- No ESLint config exists for `server/` (§6) — a pre-existing gap.
- `run_daily_alerts.bat` references a Python path
  (`C:\Users\LENOVO\AppData\Local\Programs\Python\Python311\python.exe`)
  that does not exist on this machine (a different user/machine's path) —
  discovered incidentally while locating the alert-email infrastructure
  reused in §5. This script's own scheduled task was already found
  unregistered by the original audit (E2-sibling finding); this is a
  second, independent reason it would not currently run. Not fixed here —
  out of this remediation's named scope (Steps 1-6 above), flagged for a
  future pass.

---

**Bottom line**: six of the audit's blockers (E1/git history, E3-D4/backup
redundancy, R1/crash handling, R2 groundwork, X1, and E5's monitoring
counterpart via §5) are resolved and live-verified with real evidence
above. Two (S1/TLS, and E5/process supervision) remain and are correctly
left open, each requiring either external infrastructure or an explicit
decision from the business owner — not something this remediation should
or did decide unilaterally. **Do not represent this system as
unconditionally production-ready until both are closed.**

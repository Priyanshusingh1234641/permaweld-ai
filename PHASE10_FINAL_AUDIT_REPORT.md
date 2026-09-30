# Phase 10 — Final Quality, Security & Production Readiness Audit

**Audit only. No code was modified.** Findings below are evidence-based: either read directly from current source files this session, or confirmed by live HTTP calls against freshly-started servers, or by independently re-running the full test suites. Prior phase reports were used only as a navigation aid — every load-bearing claim below was re-verified against the actual current file or a live request, not assumed correct.

**Methodology note**: four parallel research sub-agents were dispatched for the areas of this audit outside this session's own first-hand build history (security/secrets, backup/git, web/-vs-next-app role parity, frontend route completeness). All four failed with a server-side rate-limit error before returning findings. Rather than retry and risk further delay, every one of those areas was investigated directly by this session instead, using the same tools (Read/Grep/Bash) a sub-agent would have used — the evidence below reflects that direct investigation, not sub-agent output.

---

## 1. Executive Summary

The application layer (authentication, role enforcement, the Smart Features stack, automation safety) is substantially sound, well-tested (376 frontend + 489 backend tests, independently re-run and confirmed this session), and the safety-critical files (Kill Switch, Safe Action Framework, Approval Engine, Circuit Breaker, Rate Limiter) are confirmed structurally correct and **unmodified since Sep 3** — no Smart Feature phase (6–9) ever touched them. `web/` remains confirmed untouched.

However, two **CRITICAL** infrastructure gaps make this system unsafe to treat as production-ready in its current state, independent of application code quality: **there is no version control in practical use (zero git commits after ~2 months of development)**, and **the backup system is stale (last run before any Smart Feature work existed) and does not cover any Smart Features data at all** (alert acknowledgements, alert lifecycle history, daily snapshots, the quotation log). If the disk holding this repository were lost today, essentially all Phase 1–9 work and all real business records created since July 4 would be unrecoverable.

Application-level findings are otherwise HIGH/MEDIUM in severity (a frontend-only stock-data visibility gap, legacy scheduler emails outside Kill Switch coverage, CORS pinned to a stale default) — none of them CRITICAL on their own, but worth remediating before any real user beyond the current developer relies on this system.

## 2. Architecture Verified

- **Backend**: Express (`server/`) + FastAPI (`fastapi_service/`) + `agent_core/` (framework-agnostic business/safety logic), matching every prior phase's documented topology.
- **Frontend**: `next-app/` (Next.js 16, the active development target) and `web/` (legacy Vite, confirmed untouched, still required by real consumers).
- **Data**: durable JSON files under `data/agent_reports/` (kill switch, safe actions, activity log, alert acknowledgements, alert lifecycle) plus Excel/JSON business registers under `data/desk*_*/`, `data/quotations/`, and one legacy SQLite DB (`data/permaweld.db`) confirmed non-authoritative and correctly labeled as such wherever displayed.
- **Schedulers**: 5 total cron registrations across 3 files — `scheduler.ts` (3 legacy jobs), `snapshotScheduler.ts` (1), `alertObservationScheduler.ts` (1) — confirmed a complete inventory by grep, no hidden scheduler exists elsewhere.

## 3. Role-Based Security Results

- **JWT**: access token 15m expiry, refresh token 7d expiry in an httpOnly, `sameSite: strict`, `secure` (prod-only) cookie (`server/src/auth/jwt.ts`, `auth.routes.ts`). `JWT_SECRET`/`JWT_REFRESH_SECRET`/`FASTAPI_SHARED_SECRET` all use `required(...)` — **the app refuses to start without them set**, no insecure default. Logout clears the refresh cookie only (no server-side token blocklist) — a stolen, still-valid access token remains valid for up to 15 minutes after logout; this is a standard, low-risk tradeoff for a short-lived JWT, not flagged as a defect.
- **401 vs 403**: confirmed live — every endpoint tested (old and new) returns `401` with no token, `403` for FastAPI's own role check when a valid-but-unauthorized role is presented (see §14).
- **Login security**: bcrypt for current accounts; a legacy unsalted-SHA256 path exists but is structurally gated behind a forced `mustReset` flow before a real session is ever issued (`auth.routes.ts`) — correct migration pattern, not a live vulnerability. Login rate limiter (5/15min) **live-confirmed this session**: 5 real 401s, 6th attempt returned `429`.
- **Role parity, 5 domains checked (`web/` RoleRoute vs. `next-app` role array vs. backend `requireRole`)**: Accounts (md,desk3), Tally (md), Quotation (md,desk1,desk2) — **all three layers match exactly** in every case checked.
- **FINDING — frontend-only enforcement gap (stock)**: `server/src/routes/stock.routes.ts` gates only `POST /dispatch` to `requireRole("md","desk4")`; `GET /summary`, `GET /products`, `GET /products/:name`, and `GET /dispatch-log` are gated `requireAuth` only — **any authenticated role (desk1/desk2/desk3) can call these directly**, even though `next-app`'s Stock Overview/Movement pages are hidden from them by `STOCK_ROLES=[md,desk4]`. The code comment confirms this is a deliberate, pre-existing (pre-Phase-6) design choice so desk1/desk2 can look up product names/prices for quotations/invoices — but `/dispatch-log` and the full `/summary` payload go beyond a bare product catalog into real stock-movement data. **Classified HIGH** — not a newly introduced bug, but a real, currently-exploitable-by-any-logged-in-user gap between what the UI shows and what the API returns. See §8 finding #1.
- **Legacy `/alerts` (Phase 8 fix)**: live-confirmed still role-filtered and still `401` unauthenticated.

## 4. Data Authority Results

| Area | Classification | Evidence |
|---|---|---|
| Outstanding (OutstandingAgent) | **AUTHORITATIVE / REAL** | Unchanged pipeline; live-confirmed 200/403 role gate this session |
| Outstanding (SQLite `permaweld.db`) | **STALE / non-authoritative** | Never displayed as if authoritative; the one place it surfaces (Forecasting's "Collection Risk" card) is explicitly labeled `STALE` with a note naming the real authoritative figure and warning "never merge these two numbers" (`next-app/lib/domain/forecasting.ts`) — verified correct, not a gap |
| Stock quantity | **REAL, live** | Unchanged |
| Stock value (SQLite) | **STALE, labeled** | `stock_value_sqlite_freshness_warning`, unchanged, still surfaced distinctly everywhere it's used |
| Quotation (`quote_log.json`) | **REAL** | Sole source, unchanged; no discount logic exists or was added |
| Forecasting (FX Risk) | **REAL** | Live USD/INR quote, correctly labeled |
| Forecasting (other risk categories, stock/sales) | **STALE, labeled** | Same SQLite snapshot, correctly labeled per `classifyRiskSource()` |
| Working Capital | **REAL** | `SourceBadge kind="REAL"`, sourced from the billing register's own outstanding fields, not the SQLite table |
| Historical Snapshots | **REAL** | Unchanged, zero/one/two-snapshot handling still explicit |
| Alert Lifecycle History | **REAL, observation-only** | Cannot exist before a genuine scheduled observation; `data_quality` category correctly excluded (in-memory Approval Engine source) |

**No accidental mixing of the authoritative and non-authoritative outstanding figures was found anywhere in the current codebase.** This is the single most safety-critical data-authority rule in the project and it holds.

## 5. Smart Feature Quality Results

Re-verified (not re-derived) via this session's own passing test suite plus direct code inspection:

- Alert identity (`category:type:source`) remains the single, deterministic scheme across the live Alert Center, the Command Center, and the new Lifecycle Observation Engine — confirmed no second identity system exists.
- Deduplication is structural (dict-keyed by id) — a recurring alert cannot create unlimited records; confirmed by unit test and by a live double-observation call (Phase 9) that produced zero new records on repeat.
- Acknowledgement's exact-`(id, explanation)` match rule correctly prevents a materially changed alert from being silently hidden — confirmed by test and by a live test this session's predecessor performed (a deliberately mismatched acknowledgement was correctly rejected as unacknowledged).
- Lifecycle transitions (NEW→ACTIVE→RESOLVED→REACTIVATED) are observation-driven only; `activation_date` cannot be set except by a real observation call — no fabricated prior history is possible by construction.
- Voice, Personalized Welcome, Command Center, Alert Center: no code drift found versus their own phase reports on direct spot-check of the current files.

## 6. Scheduler & Automation Results

| Job | Reads | Writes/Sends | Idempotent? | Kill Switch? | Duplicate-process guard? |
|---|---|---|---|---|---|
| `dailyAlertCheck` (9am) | Legacy `/alerts` (raw dataframes) | **Real email** via `/notifications/send-email` if critical/high count > 0 | **No** — re-running resends the email | **No** | No (in-process `started` flag only) |
| `eveningSummary` (6pm) | `/sales/years`, `/overview` | **Real email** | **No** | **No** | No |
| `autoStockReport` (Mon 8am) | Stock data (via FastAPI) | **Real email** (`send_email: true`); `send_whatsapp` is hardcoded `false` — **confirms no autonomous WhatsApp send exists in this path today** | **No** | **No** | No |
| Daily Snapshot (7am, Phase 2) | Real agent pipelines | Only its own `daily_snapshots.json` | Yes (upsert by date) | N/A (no automation to gate) | No |
| Alert Observation (hourly, Phase 9) | Real agent pipelines | Only its own `alert_lifecycle.json` | Yes (confirmed live, twice) | N/A | No |

**FINDING (HIGH)**: the 3 legacy jobs send real external emails and are **not gated by the Kill Switch or Approval Engine at all** — they predate both and were never wired in. An MD who activates the Kill Switch believing "no automated action will occur" would still receive/trigger these scheduled emails on their normal cadence. This is a genuine safety-coverage gap, not a newly introduced one.

**FINDING (MEDIUM)**: none of the 5 scheduled jobs has any duplicate-process-execution protection (no PID/lock file) — if two Express processes were ever run simultaneously (e.g. a botched deploy), both would fire every cron job at the same wall-clock time, causing duplicate emails and duplicate (though harmless, since idempotent) snapshot/observation writes. Low likelihood in this single-instance deployment, but undocumented until now.

## 7. Agent Safety Results

Directly re-inspected (not assumed) this session: `agent_core/actions/action_types.py` confirms `SafeActionType` has exactly 6 record-only members (no business-file write, no external message in any of them) and `FORBIDDEN_ACTION_TYPES` is a separate plain-string `frozenset` (`PAYMENTS, TALLY_WRITES, INVENTORY_MODIFICATIONS, INVOICE_MODIFICATIONS, CUSTOMER_BALANCE_CHANGES, PRICE_CHANGES, AUTONOMOUS_PURCHASES, EXTERNAL_MESSAGES`) that **cannot be coerced into a `SafeActionType` member by construction** — confirmed structurally, not by documentation. `agent_core/operations/{kill_switch,circuit_breaker,rate_limiter}.py` and `agent_core/{approval/approval_engine,actions/safe_action_executor}.py` all carry an **unmodified filesystem timestamp of Sep 3**, predating every Smart Feature phase (6–9) — direct proof none of this session's or the prior three phases' work ever touched them.

**No autonomous financial execution path exists** — confirmed structurally, consistent with every prior phase's audit, re-verified rather than re-trusted.

## 8. Security Findings

See `PHASE10_SECURITY_AND_PRODUCTION_READINESS.md` for the full, classified list. Headline items:

1. **HIGH** — Stock read endpoints open beyond `requireAuth` (§3).
2. **HIGH** — CORS `origin` defaults to `http://localhost:5173` (Vite's port); `WEB_ORIGIN` is unset in `.env`. Mitigated for `next-app` today by its own dev-time rewrite proxy (`next.config.ts`, same-origin from the browser's perspective) — but this is a dev-only mitigation, not a production CORS policy, and would need explicit configuration before a real production deployment.
3. **MEDIUM** — `requireMd()` is independently re-defined in 4 separate route files rather than imported from one shared module — a maintenance-drift risk, not a live hole (each copy is correctly implemented).
4. **No hardcoded secrets found** in any source file — `JWT_SECRET`, `JWT_REFRESH_SECRET`, `FASTAPI_SHARED_SECRET` are all required env vars with no fallback.
5. **Doc Reader upload**: memory-storage only (no disk write, no path-traversal surface), 15MB limit, forwarded to FastAPI with the internal secret — no issue found.

## 9. Backup & Recovery Results

**CRITICAL.** `backup_system.py`'s `BACKUP_FILES` list covers only the 8 original legacy Excel files plus `users.json`/`login_history.json` — **it includes none of**: `data/agent_reports/*.json` (activity log, kill switch state, safe action records, alert acknowledgements, alert lifecycle history), `data/quotations/quote_log.json`/`quote_counter.json`, or `data/cross_desk_notifications.json`. Only **one backup ZIP exists on disk**, dated **July 4** — before any Smart Feature phase existed. The Windows Task Scheduler entry (`setup_backup_scheduler.bat` creates `PermaweldDailyBackup`) is **confirmed NOT currently registered** on this machine (`schtasks /query` returns "task not found") — automated backup is not running today. Restore (`backup_system.py::restore_backup()`) is genuinely implemented (real `zipfile`/`shutil` logic, gated `requireMd` via `backup.routes.ts`'s `POST /restore`) but was **not live-tested this session** (no dry run was performed, to avoid touching real files) — its presence in code was confirmed by reading, not by executing it.

## 10. Git/Version Control Results

**CRITICAL.** `.git/` exists (initialized ~July 4) but `git log` reports **"your current branch 'main' does not have any commits yet"** and `git ls-files` returns **zero tracked files**. `git branch -a` shows no branches (an unborn `main`). **Every file in this ~2-month, 9-phase project is untracked.** `.gitignore` is present and well-configured (excludes `.env`, `credentials.json`, `token.json`, `users.json`, `data/`, `node_modules/`, `__pycache__/`, `.venv/`, build artifacts) — confirmed via `git check-ignore -v` that these would correctly be excluded **if** a commit were ever made. This is filesystem/git-porcelain evidence only; no claim is made beyond what `git log`/`git ls-files`/`git status` directly show.

## 11. Frontend & Route Results

Direct diff of `next-app/components/layout/nav-config.ts`'s 42 hrefs against the 42 actual non-dynamic page directories under `app/(dashboard)/`: **zero orphans in either direction** — every nav entry has a real page, every real page has a nav entry (the 2 dynamic detail routes, `/agents/[agentId]` and `/approvals/[id]`, are correctly reached via in-page links, not sidebar nav, and were excluded from this comparison as expected). **Zero `comingSoon: true` flags remain** (confirmed by grep). Spot-checked pages (Forecasting, Working Capital, Outstanding, Insights) all use the shared `SectionSkeleton`/`ErrorState`/`EmptyState` components — no fabricated fallback values found anywhere touched this session.

## 12. Original web/ Compatibility

Confirmed via `git status --porcelain -- web` / `git diff --stat -- web`, both before and after this audit: untracked directory, zero diff. Phase 8's legacy `/alerts` role-filtering fix live-confirmed still intact and still returning role-scoped data with the exact same response shape `web/`'s `Alerts.tsx` expects.

## 13. Voice Readiness

**CODE VERIFIED** (this session and cumulatively across Phases 6–9): deterministic intent matching, role permission checks reusing `lib/domain/roles.ts` exactly, all 7 blocked intents structurally unroutable to any write path, data-authority-safe query responses (never fetches the SQLite outstanding figure). **NOT LIVE BROWSER / MICROPHONE VERIFIED** — no browser automation tool was connected in this session or any prior Smart Feature phase; this has been honestly disclosed at every phase and remains true today. Do not treat any prior phase's voice work as browser-tested — it has never been.

## 14. Test Results

Independently re-run this session (not assumed from the user's stated numbers):

```
Frontend: 38 files / 376 tests — all passing
Backend:  489 tests — all passing (0 skipped)
```

Both counts **match** what was reported at the end of Phase 9 — confirmed correct, not merely trusted.

## 15. Live Verification Results

Fresh FastAPI (`:8000`) + Express (`:4000`) servers, this session; ports confirmed free before starting and after stopping; no orphaned process remained (`tasklist` confirmed).

| Check | Result |
|---|---|
| 7 representative endpoints (old + new), no token | All `401` |
| Legacy `/alerts`, no token | `401` (Phase 8 fix intact) |
| FastAPI `/health` (public path) | `200` |
| FastAPI alert-lifecycle, no internal secret | `401` |
| Login, 5× wrong credentials | `401` ×5, then `429` on the 6th — **rate limiter live-confirmed working** |
| Outstanding Intelligence, role=desk1 (FastAPI internal-secret bypass of Express) | `403` |
| Outstanding Intelligence, role=md | `200` |
| Stock Intelligence, role=desk1 | `403` |

**Method disclosed honestly**: role-based 403/200 checks used the FastAPI internal-secret header directly (the same header Express attaches after verifying a real JWT) — this exercises the real role-check logic but is **not** a full JWT round-trip through Express, since no test credentials were available or guessed. This is the same disclosed methodology every prior phase has used.

**NOT LIVE VERIFIED — CREDENTIAL ACCESS NOT AVAILABLE**: a real login, a real desk-role JWT obtained through Express, any in-browser click-through, backup restore execution, and Windows Task Scheduler registration were not tested — no credentials, no browser tool, and (for the scheduler/restore) no destructive action was performed against real files.

**Side effect disclosed**: the login rate-limit test consumed 5 of this IP's 5 allowed attempts in the current 15-minute window — a real login attempt from this machine within that window will also be rate-limited. This clears automatically; no account or credential was affected.

## 16. Findings by Severity

**CRITICAL**
1. Zero git commits — no version-controlled recovery path for ~2 months of work.
2. Backup is stale (July 4, pre-dates all Smart Features) and excludes all Smart Features data (`data/agent_reports/*`, `quote_log.json`, `cross_desk_notifications.json`) — combined with #1, this data has **no recovery path at all** if lost.

**HIGH**
3. Stock read endpoints (`/summary`, `/products`, `/products/:name`, `/dispatch-log`) accessible to any authenticated role beyond `requireAuth` — frontend-only enforcement for non-md/desk4 roles.
4. The 3 legacy scheduled email jobs are not gated by the Kill Switch or Approval Engine.
5. CORS `origin` defaults to a stale port (5173); `WEB_ORIGIN` unset in `.env` (mitigated today by `next-app`'s dev proxy, not a production-safe configuration as-is).

**MEDIUM**
6. No duplicate-process-execution protection on any of the 5 schedulers.
7. Backup's Windows Task Scheduler entry is not currently registered — even the (incomplete) legacy backup isn't running automatically today.
8. `requireMd()` duplicated locally in 4 route files instead of one shared middleware.
9. Backup restore's code path was read but not live-tested.

**LOW / INFORMATIONAL**
10. Legacy SHA256 password fallback still present (correctly gated behind forced reset, not itself exploitable).
11. `automation`-category alert lifecycle is restart-sensitive (already documented in Phase 9).

## 17. Production Readiness Verdict

# READY FOR CONTROLLED PILOT — NOT READY FOR PRODUCTION

The application layer is solid enough for a controlled pilot with a small, trusted user group (the current single MD user plus a few desk accounts) under supervision. It is **not** ready for unsupervised production use until the two CRITICAL infrastructure gaps (git, backup) are closed — those are not application bugs, they are the difference between "a bad day" and "irrecoverable loss of the business's quotation log, outstanding history, and every Smart Feature record built since July."

## Recommended Next Actions (for your review — no code changed)

1. **Immediately**: make a real backup of the entire repository by any means available (a manual zip of the whole folder, external drive, cloud sync) as a stopgap — this takes minutes and costs nothing, independent of any code change.
2. **Decide, then approve**: initialize real git version control (first commit) and/or expand `backup_system.py`'s file list to include `data/agent_reports/*`, `data/quotations/*`, `data/cross_desk_notifications.json` — both are infrastructure decisions I did not make unilaterally, consistent with "audit only, no code changes."
3. **Decide**: whether the stock read-endpoint scope (desk1/2/3 can query `/summary`/`/dispatch-log` directly) is acceptable as-is (it may be — the original design intent was product-catalog access for quotations) or needs tightening.
4. **Decide**: whether the 3 legacy scheduled emails should be brought under Kill Switch coverage, and set an explicit `WEB_ORIGIN` for whatever production topology is eventually chosen.
5. Wait 15 minutes before your next real login attempt (this audit's rate-limit test).

STOP. No Phase 11 work has begun. Awaiting your review and explicit approval before any implementation.

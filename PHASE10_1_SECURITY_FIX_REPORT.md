# Phase 10.1 — Security Fix Report

Fixes the CRITICAL and HIGH findings from `PHASE10_SECURITY_AND_PRODUCTION_READINESS.md`. Companion document: `PHASE10_1_IMPLEMENTATION_REPORT.md` (files/tests/live-verification detail). No unrelated feature work, no business-calculation changes, `web/` untouched.

## 1. Findings addressed

| # | Finding | Severity | Status |
|---|---|---|---|
| 1 | Git has zero commits, no version-controlled recovery path | CRITICAL | **Reported only** — no `git init`/commit performed, per explicit instruction. See §2. |
| 2 | Smart Features data (Phases 6-9) not covered by any backup | CRITICAL | **Fixed** — `backup_system.py` now sweeps this data. See §3. |
| 3 | Stock read endpoints gated `requireAuth` only, not `requireRole` | HIGH | **Fixed for 1 of 4 endpoints** — the other 3 confirmed genuinely needed open, evidence below. See §4. |
| 4 | Legacy scheduled email jobs bypass Kill Switch | HIGH | **Fixed** — all 3 jobs now check the Kill Switch before sending. See §5. |
| 5 | CORS falls back to a stale hardcoded dev port | HIGH | **Fixed** — origins now resolve from environment configuration. See §6. |

## 2. Git — reported, not modified

```
$ git status --porcelain | wc -l
199
$ git log --oneline -5
fatal: your current branch 'main' does not have any commits yet
```

Unchanged since Phase 10: `.git/` exists but has never received a commit. **No git command that creates history was run this phase** (no `init`, no `add`, no `commit`) — this finding remains open by design, per explicit instruction to treat Git setup as a separate, later, explicitly-approved step.

**Recommended Git setup** (for that later step, not executed now):
1. `git add` the tracked source (respecting the existing, already-correct `.gitignore` — verified via `git check-ignore -v` in Phase 10 to already exclude `.env`, `credentials.json`, `token.json`, `users.json`, `data/`, and build artifacts).
2. A first commit capturing the current working state as a baseline, before any further phase work, so there is at least one recoverable point.
3. Going forward, a commit per completed phase (this project's natural unit of work) gives a working version-control safety net without requiring a change in day-to-day workflow.

## 3. Backup coverage — expanded

### Architecture before
`backup_system.py::BACKUP_FILES` covered only 8 legacy Excel files + `users.json` + `login_history.json`. Nothing from Phases 6-9 (daily snapshots, alert acknowledgement/lifecycle, agent activity/reports, safe action records, quotation logs, cross-desk notifications, kill switch state) was ever backed up. Only one backup existed on disk, dated before Phase 1.

### Investigation finding (load-bearing for the fix design)
agent_core's JSON stores resolve their folder as `Path("data") / "agent_reports"`, relative to whatever the running process's cwd happens to be. This is not a theoretical ambiguity — live-confirmed in this environment: **both** `data\agent_reports\` (repo root) and `fastapi_service\data\agent_reports\` currently hold a **different** `agent_activity_log.json` (382 KB vs 71 KB, different mtimes). A backup that only checked one location would silently lose real data. `automation_kill_switch.json` and `safe_action_records.json` exist only in the `fastapi_service/` copy; the older, pre-Smart-Features `report_*.json` health-check files exist only in the root copy.

### Architecture after
`backup_system.py` now also sweeps, into a `dynamic/` folder inside the same zip:

| Category | Source | Zip path |
|---|---|---|
| Agent reports (root) | `data/agent_reports/*.json` | `dynamic/agent_reports_root/` |
| Agent reports (FastAPI) | `fastapi_service/data/agent_reports/*.json` | `dynamic/agent_reports_fastapi/` |
| Quotation log | `data/quotations/quote_log.json` | `dynamic/quotations/quote_log.json` |
| Quote counter | `data/quote_counter.json` | `dynamic/quote_counter.json` |
| Cross-desk notifications | `data/cross_desk_notifications.json` | `dynamic/cross_desk_notifications.json` |

Both `*.json` sweeps are **name-agnostic** (not a hardcoded filename list) — this naturally covers every current store (`alert_lifecycle.json`, `alert_acknowledgements.json`, `daily_snapshots.json`, `automation_kill_switch.json`, `safe_action_records.json`, `agent_activity_log.json`) plus the legacy `report_*.json` files, without needing to be updated every time a new store is added.

**Deliberately excluded, and why:**
- `credentials.json`, `token.json`, `.env` — secrets; a `NEVER_BACKUP_NAMES` guard skips them by name even if one ever appeared inside a swept directory (defense in depth — none currently do).
- `data/quotations/*.pdf` (generated quotation documents) — presentation output derived from `quote_log.json`, not the authoritative record itself, and unbounded in count; same reasoning as excluding build artifacts.
- Approval Engine records — `agent_core/approval/approval_engine.py` is in-memory only by design; there is no file on disk for this category, confirmed by reading the module. Nothing is silently missing; it genuinely does not exist.

**Manifest**: every backup run now writes `manifest.json` into the zip, listing exactly what was `included`, what was `skipped_not_found` (optional/missing — not a failure), what `failed` (an actual copy error), and the `excluded_by_design` list above. The same object is also returned from `run_backup()`'s result dict (`result["manifest"]`), additive and backward compatible with the existing API contract.

**Restore**: `restore_backup()` now also restores the `dynamic/` tree — the two `agent_reports` subfolders are restored back to their own distinct real directory (never merged), and the 3 fixed files back to their real absolute paths. A dynamic file/folder absent from an older (pre-Phase-10.1) backup is recorded as `skipped`, not `failed` — missing-file-safe, per instruction. The pre-existing static-file restore behavior (`BACKUP_FILES`, `clean_old_backups`, `list_backups`) is **unchanged**.

**Testing**: verified with an isolated sandboxed test (temp directories only, monkeypatched `BASE_DIR`/`BACKUP_DIR`/`AGENT_REPORTS_DIRS`/`DYNAMIC_FILES` — never touched the real `backups/` folder or real `data/`). Confirmed: both agent_reports directories swept and correctly disambiguated on restore; a planted `credentials.json` inside a swept directory was correctly excluded; a planted `.pdf` was correctly excluded; missing static files landed in `skipped`, not `failed`; the real, single, pre-existing backup (`Permaweld_Backup_manual_20260704_221652.zip`, dated Jul 4) was never touched (confirmed unchanged size/mtime before and after this work) — **no existing backup was deleted or modified**.

## 4. Stock endpoint authorization — precise, per-endpoint

### Method
Rather than assume all 4 flagged endpoints needed `requireRole`, each was checked against its actual real callers (grep across both `web/` and `next-app/`), per instruction to avoid blindly adding role checks.

| Endpoint | Real caller(s) found | Decision | Reasoning |
|---|---|---|---|
| `GET /stock/summary` | `web/src/pages/DataEntry.tsx:374` — reads `categories[x].total_bal`, page open to every desk role | **Left open** (`requireAuth` only) | Genuine, currently-working cross-desk need. Restricting it would break DataEntry.tsx for desk1/desk2/desk3. |
| `GET /stock/products` | Quotation/Invoices pages (desk1/desk2) doing product/price lookups | **Left open** | Same catalog-lookup need, pre-existing and legitimate. |
| `GET /stock/products/:name` | Same as `/products` | **Left open** | Same reasoning. |
| `GET /stock/dispatch-log` | `web/`: **zero callers**. `next-app`: only `app/(dashboard)/stock-movement/page.tsx`, which already self-gates with `RequireRole allow={STOCK_ROLES}` (md/desk4) | **Restricted** — `requireRole("md", "desk4")` added | Every real consumer of this detailed per-event data is already md/desk4-only; the backend-open state was a frontend-only enforcement gap, not a deliberate design choice. |

`/stock/summary` does include a genuine financial figure (`total_value`) in its payload alongside the catalog data, but the real, currently-working caller (`DataEntry.tsx`) only reads `total_bal` per category — restricting the endpoint would break that real workflow with no compensating security benefit, since the underlying data need is legitimate for every desk.

**Live-verified** (fresh servers, real JWTs signed with the actual `JWT_SECRET`, exercising the real Express `requireAuth`/`requireRole` middleware — not a FastAPI-only check):

| Request | Result |
|---|---|
| `GET /api/stock/summary` as desk1 | `200` |
| `GET /api/stock/products` as desk1 | `200` |
| `GET /api/stock/dispatch-log` as desk1 | `403 {"error":"Not permitted for your desk"}` |
| `GET /api/stock/dispatch-log` as desk4 | `200` |
| `GET /api/stock/dispatch-log` as md | `200` |
| `GET /api/stock/dispatch-log` no token | `401 {"error":"Missing bearer token"}` |

No FastAPI/business-logic file was touched — the fix is entirely at the Express authorization layer (`server/src/routes/stock.routes.ts`).

## 5. Legacy scheduler Kill Switch integration

### Per-job classification

| Job | Trigger | Reads | External send? | Recipient | Automatic? | Duplicate-message risk | Existing safeguard |
|---|---|---|---|---|---|---|---|
| `dailyAlertCheck` | cron, 9am daily | `/alerts` | Yes — real email | `REPORT_EMAIL_TO`/`ALERT_TO_EMAIL` | Yes | Real (re-sends same alerts daily) | None before this fix |
| `eveningSummary` | cron, 6pm daily | `/sales/years`, `/overview` | Yes — real email | same | Yes | Real (daily) | None before this fix |
| `autoStockReport` | cron, 8am Monday | stock report generator | Yes — real email (WhatsApp hardcoded off) | fixed report recipients | Yes | Real (weekly) | None before this fix |

All 3 classified **EXTERNAL ACTION** (each performs a real external email send). None previously checked the Kill Switch or Approval Engine.

### Decision: Kill Switch only, not Approval Engine
These are routine status/notification emails, not business-execution actions (no payment, inventory, invoice, or price change — the Approval Engine's actual stated scope per `agent_core/actions/action_types.py`'s `FORBIDDEN_ACTION_TYPES`). Routing them through the Approval Engine would require a human to approve every scheduled status email, which would break the existing, working notification workflow disproportionately to the actual risk. The Kill Switch is the correct, minimal safety gate: it is exactly the mechanism this project already uses to let an authorized user (md/desk4, per `APPROVER_ROLES`) halt all automation output on demand, and these 3 jobs were the last automation surface in the codebase not honoring it.

### Implementation
`server/src/services/scheduler.ts`'s shared `runJob()` wrapper (used by all 3 jobs, and by the manual `runJobNow()` trigger) now calls `POST /agent-core/operations/kill-switch` before running the job body. If `.active` is `true`, the job is skipped and recorded with a new, distinct `lastResult: "skipped"` status (previously only `"success"`/`"error"` existed) — never conflated with a real send. If the kill-switch status check itself errors (e.g. FastAPI transiently unreachable), the check **fails open** (logs a warning, lets the job proceed) — a transient network blip must not silently and permanently disable every legacy report email; the Kill Switch remains fully effective for any activation state it can actually observe.

**Verified structurally** (reading the code path, confirming `runJob` is the single choke point for all 3 jobs plus manual triggering) — **not** verified by triggering a real send, per instruction not to trigger real external emails during testing. No server/ test runner exists to add an automated regression test against (see `PHASE10_1_IMPLEMENTATION_REPORT.md` §Tests for the full disclosure of this pre-existing gap).

## 6. CORS — environment-driven, no hardcoded production domain

### Before
`origin: env.webOrigin`, where `webOrigin` fell back to `"http://localhost:5173"` (a specific Vite dev port) whenever `WEB_ORIGIN` was unset — confirmed unset in `.env`. Not exploitable today only because next-app's dev-time rewrite proxy makes browser requests same-origin, sidestepping CORS entirely for next-app's own traffic.

### After
`server/src/config/env.ts` now resolves `corsAllowedOrigins` in this order:
1. `CORS_ALLOWED_ORIGINS` (new, comma-separated) — the real production configuration knob. **No production domain is hardcoded anywhere in code.**
2. `WEB_ORIGIN` (the old variable) — honored as-is for backward compatibility, so a deployment that already set it is unaffected.
3. Development-only fallback (`NODE_ENV !== "production"`): `["http://localhost:5173", "http://localhost:3000"]` — covers both `web/`'s Vite dev server and next-app's dev server.
4. Production with neither set: `false` (deny every cross-origin request) — a safe failure closed, not a silent wildcard or stale localhost value — paired with a startup `console.warn` so this isn't a silent footgun.

`server/src/index.ts` consumes `env.corsAllowedOrigins` in the `cors()` config; `env.webOrigin` no longer exists (confirmed via grep it had exactly one other consumer — `index.ts`'s own CORS block — before removal, so nothing else could break).

**Live-verified** (fresh Express server, dev mode):

| Origin header | Result |
|---|---|
| `http://localhost:5173` (web/'s Vite dev server) | `Access-Control-Allow-Origin: http://localhost:5173` |
| `http://localhost:3000` (next-app dev) | `Access-Control-Allow-Origin: http://localhost:3000` |
| `http://evil.example.com` | No `Access-Control-Allow-Origin` header (rejected) |

Also unit-checked all 4 resolution branches directly (`CORS_ALLOWED_ORIGINS` set in prod, legacy `WEB_ORIGIN` set in prod, neither set in prod → `false`, neither set in dev → dev-safe default) — all matched the intended design exactly.

## 7. Data Authority Rule — unaffected

None of the 5 fixes touch OutstandingAgent, Smart Stock, Smart Quotation, or Sales calculations. `/stock/summary`'s payload and computation are untouched — only its Express-layer authorization gate for the sibling `/dispatch-log` endpoint changed. No fabricated data, no alternate financial calculation, no duplicate business authority introduced anywhere in this phase.

## 8. Remaining known risks (not fixed this phase, by design)

- **Git**: still zero commits — recommendation given in §2, execution deferred to an explicit future approval.
- **No duplicate-process guard on any of the 5 cron jobs** (Phase 10 finding #4, MEDIUM) — not in this phase's CRITICAL/HIGH scope.
- **`requireMd()` redefined in 4 route files** (Phase 10 finding #5, MEDIUM) — cosmetic, not in scope.
- **`server/` (Express layer) has no automated test runner at all** — confirmed this phase (no `jest`/`vitest`/`supertest`, no test script in `server/package.json`, zero `*.test.ts` files). This is a pre-existing gap, not introduced now; the stock-auth and CORS fixes were verified live (real JWTs against real middleware) rather than via unit tests, consistent with how this layer has always been verified in this project. Building out Express test infrastructure was judged out of scope for a security-fix phase (would be new tooling/infrastructure, not a minimal fix) — flagged here as a real gap worth a future, explicitly-scoped phase.
- **Legacy unsalted-SHA256 password path** and **no server-side JWT invalidation on logout** (Phase 10 findings #6/#7, LOW) — unchanged, not in this phase's CRITICAL/HIGH scope.

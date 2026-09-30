# Phase 10 — Security & Production Readiness

Companion to `PHASE10_FINAL_AUDIT_REPORT.md`. This document is the classified security findings list plus the infrastructure readiness checklist. Audit only — no code was modified.

## Security Findings (classified)

| # | Finding | Severity | Evidence | Risk |
|---|---|---|---|---|
| 1 | Stock read endpoints (`GET /summary`, `/products`, `/products/:name`, `/dispatch-log`) gated `requireAuth` only, not `requireRole` | **HIGH** | `server/src/routes/stock.routes.ts:15,26,38,54` | Any authenticated desk role (1/2/3) can query real stock data directly via API even though the Stock Overview/Movement UI pages are hidden from them (`STOCK_ROLES=[md,desk4]` is frontend-only for these specific reads). Deliberate for product-catalog needs per code comment, but `/dispatch-log` and the full `/summary` payload plausibly exceed "catalog." |
| 2 | CORS `origin` falls back to `http://localhost:5173` when `WEB_ORIGIN` is unset | **HIGH** | `server/src/config/env.ts:16`, confirmed `WEB_ORIGIN` absent from `.env` | Not currently exploitable (next-app's dev-time rewrite proxy makes browser requests same-origin, so CORS is never actually exercised for next-app today) — but this is not a production-safe CORS policy; it needs an explicit, deployment-correct value before any real deployment beyond localhost dev. |
| 3 | Legacy scheduled jobs (`dailyAlertCheck`, `eveningSummary`, `autoStockReport`) send real emails, bypassing Kill Switch and Approval Engine entirely | **HIGH** | `server/src/services/scheduler.ts:42-93` — direct `pyClient.post("/notifications/send-email", ...)` calls, no `check_automation_allowed()` anywhere in the file | Activating the Kill Switch does not stop these 3 pre-existing jobs. Not a newly introduced gap — they predate the Kill Switch (Phase 7) and were never integrated. |
| 4 | None of the 5 cron jobs (3 legacy + Daily Snapshot + Alert Observation) has duplicate-process-execution protection | **MEDIUM** | No PID/lock file found in any scheduler file; each only guards against double-registration *within one process* via a `started` boolean | Two simultaneously running Express processes would both fire every job at the same time — duplicate emails (jobs 1-3, not idempotent) and duplicate (but harmless, idempotent) snapshot/observation writes. |
| 5 | `requireMd()` independently redefined in 4 separate route files (`admin.routes.ts`, `backup.routes.ts`, `scheduler.routes.ts`, `settings.routes.ts`) instead of one shared import | **MEDIUM** | Confirmed by grep across all 4 files — each has its own local function with identical logic | Not currently a hole (all 4 copies correctly check `role === "md"`), but a future edit to one copy without the others would silently create an inconsistency. |
| 6 | Legacy unsalted-SHA256 password hashing path still present | **LOW** | `auth.routes.ts::legacySha256()` | Structurally gated — any account still on this path is forced through `mustReset` before a real session is issued, so it cannot be used as a live session credential. Confirm no account is permanently stuck un-migrated. |
| 7 | No server-side JWT invalidation on logout | **LOW** | `auth.routes.ts::POST /logout` only calls `res.clearCookie(...)` | A stolen access token remains valid for up to its 15-minute expiry after logout. Standard tradeoff for short-lived JWTs; not classified higher because the window is small and the refresh cookie (the longer-lived credential) IS invalidated (cookie cleared, and it's httpOnly/secure/sameSite=strict). |
| 8 | Backup restore code path not live-tested | **MEDIUM** | `backup_system.py::restore_backup()` read, not executed, this session | "Implemented" was confirmed by reading; "works end-to-end" was not confirmed by running it, to avoid touching real files without explicit instruction to do so. |

**No CRITICAL security findings.** No hardcoded secret, credential, or API key was found anywhere in `server/src/`, `fastapi_service/`, `agent_core/`, or root-level Python files. `JWT_SECRET`, `JWT_REFRESH_SECRET`, and `FASTAPI_SHARED_SECRET` are all required environment variables with no insecure fallback — the application refuses to start without them.

## Infrastructure Readiness (the two CRITICAL items, detailed)

### Git / Version Control — CRITICAL

```
$ git log --oneline -20
fatal: your current branch 'main' does not have any commits yet
$ git ls-files | wc -l
0
```

`.git/` was initialized (~July 4) but has never received a single commit in the ~2 months since. `.gitignore` itself is correctly configured (would exclude `.env`, `credentials.json`, `token.json`, `users.json`, `data/`, and all build/cache artifacts if a commit were ever made — verified via `git check-ignore -v`), but this has never been exercised. **There is no version-controlled recovery path for any file in this repository today.**

### Backup & Recovery — CRITICAL

`backup_system.py::BACKUP_FILES` (the complete list backed up):
```
data/desk1_sales/sales_data.xlsx
data/desk3_accounts/billing_data.xlsx
data/desk3_accounts/outstanding_data.xlsx
data/desk3_accounts/outstanding_entries.xlsx
data/desk2_tender/tender_data.xlsx
data/stock/stock_data.xlsx
data/stock/stock_entries.xlsx
data/finance/finance_data.xlsx
users.json
login_history.json
```

**Not included, anywhere**: `data/agent_reports/*.json` (activity log, kill switch state, safe action records, alert acknowledgements, alert lifecycle history — the entire persisted output of Phases 6–9), `data/quotations/quote_log.json` + `quote_counter.json`, `data/cross_desk_notifications.json`.

Only one backup file exists on disk: `backups/Permaweld_Backup_manual_20260704_221652.zip` — dated before Smart Features Phase 1 began. The Windows Task Scheduler entry this system depends on for automation (`PermaweldDailyBackup`) is confirmed **not currently registered** (`schtasks /query` returns "task not found"). Restore (`POST /api/backup/restore`, `requireMd`-gated) is genuinely implemented in code but was not executed this session.

**Combined effect**: quotation records, alert acknowledgement/history audit trails, and daily business snapshots exist ONLY on this one machine's disk, in files that are neither git-tracked nor backed up. This is the most urgent finding in the entire Phase 10 audit.

## Production Readiness Checklist

| Category | Status |
|---|---|
| Functionally reliable | ✅ 376+489 tests independently re-passing this session |
| Authoritative real business data | ✅ No outstanding-figure mixing found anywhere; all known stale sources correctly labeled |
| Secure, correct role-based access | ⚠️ HIGH: stock read-endpoint scope (finding #1) |
| Safe automation behavior | ✅ No autonomous financial execution path exists, confirmed structurally; ⚠️ HIGH: legacy email jobs outside Kill Switch (finding #3) |
| Reliable schedulers/background jobs | ⚠️ MEDIUM: no duplicate-process guard (finding #4); Phase 9's own jobs confirmed idempotent live |
| Recoverable via backup/version control | ❌ CRITICAL on both counts |
| Ready for controlled pilot | ✅ with the CRITICAL items acknowledged and a manual interim backup taken |
| Ready for unsupervised production | ❌ Not until git + backup coverage are addressed |

## Final Verdict

# READY FOR CONTROLLED PILOT — NOT READY FOR PRODUCTION

See `PHASE10_FINAL_AUDIT_REPORT.md` §17 for the full reasoning and recommended next actions. No code was changed by this audit. STOP — awaiting explicit approval before any implementation, and Phase 11 has not begun.

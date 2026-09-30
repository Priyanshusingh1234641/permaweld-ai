# Phase 20, Part B — Snapshot & Historical Intelligence Readiness

Every claim below is from direct source/data inspection this session, not carried over from a prior phase's prose.

## 1. Which schedulers must be continuously running

5 real `cron.schedule(` call sites exist, unchanged since Phase 11/14 (re-confirmed via grep this session):

| Job | Schedule | Purpose | Must run continuously for |
|---|---|---|---|
| `dailyAlertCheck` | 9am daily | Sends a critical/high alert digest email | Timely alerting (not historical accumulation) |
| `eveningSummary` | 6pm daily | Sends a business summary email | Same |
| `autoStockReport` | Mon 8am | Sends a weekly stock report | Same |
| Daily Snapshot | 7am daily | Captures one `daily_snapshots.json` record/day | **All snapshot-dependent historical intelligence** (B1, B8's trend part, E2's extended metrics, E6, Historical Intelligence page's trend view) |
| Alert Observation | hourly | Captures alert lifecycle transitions into `alert_lifecycle.json` | Alert History's "longest active," "recently resolved," "most repeated" views |

## 2. Scheduler startup connected to production startup?

**Yes, correctly.** Read `server/src/index.ts` directly this session: all 3 real schedulers (`startScheduler()`, `startSnapshotScheduler()`, `startAlertObservationScheduler()`) start inside `app.listen()`'s own callback, immediately after the port binds succeeds — not on a separate manual trigger, not deferred. This is real production wiring, not a dev-only convenience.

## 3. PID locking

**Works correctly, re-verified from source.** `schedulerLock.ts`: a PID file (`.scheduler.lock`) is written on successful acquisition; on a subsequent start, if the file names a PID that `process.kill(pid, 0)` confirms is still alive, that process skips starting schedulers (but still serves HTTP normally — failing to acquire the lock is never fatal); if the named PID is dead (a prior crash without cleanup), the lock is safely reclaimed. Filesystem errors fail open (never block HTTP startup) with a logged warning. This exact mechanism was live-tested with 3 real process instances in Phase 14 (documented in `PHASE14_SCHEDULER_SAFETY_AUDIT.md`) — re-read the unmodified source this session and confirmed it matches that report exactly; not re-tested live this phase since the code is unchanged.

## 4. Kill Switch behavior

**Correct, re-verified from source and current live state.** `agent_core/operations/kill_switch.py`'s state file (`data/agent_reports/automation_kill_switch.json` — actually resolves to `fastapi_service/data/agent_reports/automation_kill_switch.json` in this environment, see item 7 below) was read directly this session: **currently `"active": false`** (sends allowed), with a clean history of 3 prior test toggles, each correctly turned back off after its test completed — no dangling "stuck on" state. `dailyAlertCheck`/`eveningSummary`/`autoStockReport` all check this gate (Phase 10.1, re-confirmed unchanged).

## 5. Duplicate scheduler protection

**Works, per item 3.** Not re-tested live this phase (no code changed to necessitate it); Phase 14's own live 3-process test remains the operative verification, cross-checked this session against unmodified current source.

## 6. Will snapshots genuinely accumulate over time?

**Yes, but only while a single Express process is running continuously with an unbroken clock crossing 7am daily.** Checked `data/agent_reports/` and `fastapi_service/data/agent_reports/` directly this session: **zero `daily_snapshots.json` records exist in either location** — identical to Phase 11's finding, unchanged after ~2 months, because this project's Express process has only ever been started for brief live-verification windows (minutes at a time, across many phases), never continuously across a real 7am boundary. This is confirmed to be a pure uptime gap, not a code defect — the mechanism itself is real and correct (Phase 2's `DailySnapshotStore`, unmodified).

**Contrast, evidenced this session**: `fastapi_service/data/agent_reports/alert_lifecycle.json` **does** contain real data (7.5KB, last modified 2026-09-05) — the hourly Alert Observation job has fired at least once during one of the many brief server-up windows across this project's phases (an hourly cadence is far likelier to be hit by a few-minutes-long window than a once-daily 7am one). This is genuine, real, non-fabricated accumulated history — not manufactured for this report.

## 7. Snapshot storage path stability — a real, evidenced risk found this session

**Not automatically stable — depends on which working directory FastAPI is launched from, and this project's own code already documents why.** `agent_core/snapshots/daily_snapshot_store.py`'s `DEFAULT_STORE_DIR = Path("data") / "agent_reports"` is a **relative** path, resolved against the running Python process's cwd at runtime — confirmed by reading the source directly. `backup_system.py`'s own comment (read this session) already documents the consequence: *"the real FastAPI service runs with cwd=fastapi_service/ ... but other invocations over this project's life have written to the repo-root copy too — confirmed live by both directories currently holding a different agent_activity_log.json."* Verified this session: `data/agent_reports/` and `fastapi_service/data/agent_reports/` do currently hold **different** sets of files (repo-root has only `agent_activity_log.json` + old `report_*.json` health-check files; `fastapi_service/`'s copy has `agent_activity_log.json`, `alert_lifecycle.json`, `automation_kill_switch.json`, `safe_action_records.json`).

The project's own real startup script (`package.json`'s `"dev:py": "cd fastapi_service && uvicorn main:app --reload --port 8000"`, confirmed this session) already establishes the **correct** convention: cwd = `fastapi_service/`. As long as every real deployment starts FastAPI this same way, `daily_snapshots.json` (and every other agent_core JSON store) will land in exactly one place, `fastapi_service/data/agent_reports/`. **The risk is operational, not architectural**: any deployment script, process manager, or manual command that starts `uvicorn main:app` from a different working directory would silently begin writing a second, separate, un-merged history — with no error, no warning, and no data loss visible until someone compares the two files. This is documented for `PHASE20_DEPLOYMENT_READINESS_CHECKLIST.md` as a mandatory, explicit deployment requirement, not fixed in code this phase — see Part E.

## 8. Can a restart accidentally lose historical state?

**No, as long as the storage directory itself isn't deleted.** Both `DailySnapshotStore` and `AlertLifecycleStore` write to a plain JSON file that persists across process restarts (no in-memory-only state, no temp directory). `backup_system.py` (Phase 10.1) sweeps every `*.json` file in **both** candidate `agent_reports` directories generically — it does not hardcode filenames, so it would automatically pick up `daily_snapshots.json` the moment it starts existing, with no code change needed. Confirmed by reading `backup_system.py`'s `_sweep_agent_reports_dir()` directly this session.

## Historical Stock Intelligence / Historical Outstanding Intelligence

Both are thin wrappers around the **same single** snapshot mechanism — confirmed this session by reading `agent_core/outstanding_intelligence/outstanding_comparison.py`, which calls `agent_core.snapshots.snapshot_comparison.build_daily_comparison()` directly, not a separate store. There is exactly one snapshot store to get right; both "Historical X Intelligence" surfaces inherit its correctness (and its current emptiness) automatically.

## Summary

| Item | Status |
|---|---|
| Scheduler-to-startup wiring | CORRECT |
| PID locking | CORRECT (per Phase 14's live test, source unchanged) |
| Kill Switch | CORRECT, currently inactive (sends allowed), clean history |
| Duplicate-scheduler protection | CORRECT (per Phase 14's live test, source unchanged) |
| Snapshot accumulation today | ZERO records — pure uptime gap, not a code defect |
| Alert lifecycle accumulation today | Some real data exists (confirms the mechanism genuinely works when the server is up) |
| Storage path stability | **Conditionally stable** — correct only if every deployment starts FastAPI with cwd=`fastapi_service/`, exactly as the project's own `dev:py` script already does |
| Backup coverage | Automatic and generic — no code change needed when `daily_snapshots.json` starts existing |
| Restart data-loss risk | None, as long as the data directory itself is preserved |

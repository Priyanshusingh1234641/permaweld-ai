# Alert Observation Scheduler

## Decision (Phase 9 Decision 1): server-scheduled, not client-observed

Alert history must keep building even when MD is not logged in, the Command Center/Alert Center is never opened, or the Next.js frontend is closed entirely. A client/page-visit-driven observation mechanism (the alternative this audit originally raised) cannot guarantee that — it was explicitly rejected. Instead, Phase 9 adds a new, isolated, server-side cron job.

## Where it lives

`server/src/services/alertObservationScheduler.ts` — a **separate file**, mirroring `snapshotScheduler.ts`'s own isolation exactly:

- Its own `cron.schedule(...)` registration, its own `start...()` function, its own status object.
- Imports nothing from, and is imported by nothing in, `server/src/services/scheduler.ts` — the 3 existing protected jobs (`dailyAlertCheck`, `eveningSummary`, `autoStockReport`) are **completely untouched**, confirmed by `git diff` showing zero changes to that file.
- Calls FastAPI **directly** via `pyClient`, bypassing this server's own Express routes entirely — the exact same pattern `snapshotScheduler.ts`'s `captureDailySnapshot()` already uses.
- Uses `role: "md"` as the internal-caller convention every scheduled job in this codebase already uses for a trusted, full-authority server-side call that isn't a real logged-in session.

Started alongside the existing schedulers in `server/src/index.ts`:
```ts
startScheduler();
startSnapshotScheduler();
startAlertObservationScheduler();   // new
```

## What it calls

`POST /agent-core/alert-lifecycle/observe` (FastAPI, `fastapi_service/routers/alert_lifecycle.py`) — **no Express route exists for this path at all**. No browser client, authenticated or not, can ever reach it; only this scheduler (or a developer with direct FastAPI + internal-secret access, for testing) can trigger an observation. The endpoint itself still requires `role == "md"` as defense-in-depth, matching the internal-caller convention.

## Cadence: hourly (`"0 * * * *"`)

Chosen because:
- Frequent enough to give same-day appear/resolve granularity — a daily cadence (matching the Daily Snapshot's own 7 AM job) would miss any alert that both appears and resolves within one day.
- Infrequent enough to add negligible extra load: each observation re-reads the same Excel/JSON files the live UI's own pages already read on their own polling cadence (5-minute `staleTime` for outstanding/stock, 30s for quotation) — an hourly scheduled read is a small addition on top of that, not a new class of load.

**Must stay in sync**: `agent_core/alerts/alert_lifecycle_service.py::EXPECTED_INTERVAL_MINUTES = 60` is used only for honest gap detection (`ALERT_LIFECYCLE_ARCHITECTURE.md`'s Part D honesty rule) — if the real cron cadence above is ever changed, this constant must be changed to match, or gap detection will report false gaps. This is documented in both files' comments, cross-referencing each other.

## Failure handling

`runObservationJob()` wraps the FastAPI call in try/catch: a failure (FastAPI down, a transient network error, an internal exception) is recorded honestly in the job's own `status` object (`lastResult: "error"`, `lastError: <message>`) — it never crashes the Express process, and it never pretends an observation happened. The NEXT successful run's own gap detection (`AlertLifecycleStore.detect_gaps()`) will honestly surface the resulting real gap by comparing consecutive real `run_log` timestamps — no separate "did the scheduler fail" tracking was needed beyond what gap detection already provides from the lifecycle store's own recorded run history.

Within a single observation, a failure in any ONE category's source (e.g. stock's Excel file temporarily unavailable) does not block the other four — `agent_core/alerts/alert_observation.py::observe_current_alerts()` wraps each category observer in its own try/except, so a partial observation still honestly records whatever categories succeeded (never fabricating the failed category's alerts as "still active" or "resolved" — they are simply omitted from that one observation's input, and the lifecycle store's own resolution logic will correctly mark them RESOLVED only if a later, successful observation genuinely confirms their absence — see `ALERT_LIFECYCLE_ARCHITECTURE.md`'s note on this edge case).

## Not routed through the Approval Engine / Kill Switch / Safe Action Framework

This job never writes anything but its own isolated `alert_lifecycle.json` file (via FastAPI) — the same risk class as the Daily Snapshot job and activity logging, none of which are gated by that chain either (that chain exists to gate risky business-execution ACTIONS, and this job takes none).

## Live verification performed this phase

Fresh servers, this session: confirmed the scheduler registers and logs "Alert observation scheduler started" on Express boot; manually triggered `/agent-core/alert-lifecycle/observe` twice via the FastAPI internal-secret header (simulating exactly what the cron job does) — first call created 8 new real lifecycle records from this environment's actual current alerts, second call reported zero new/resolved/reactivated (idempotent, `total_active` unchanged) — see `SMART_PHASE9_TEST_REPORT.md` for the full transcript. The test data this created was removed afterward (see `PHASE9_KNOWN_LIMITATIONS.md`) since activating the real production history store was not something this phase was asked to do — only to prove the mechanism works.

# Phase 14 — Scheduler Safety Audit

## All schedulers, current state

| Job | File | Schedule | External action? | Kill-Switch gated? |
|---|---|---|---|---|
| `dailyAlertCheck` | `server/src/services/scheduler.ts` | 9am daily | Real email | Yes (Phase 10.1) |
| `eveningSummary` | `server/src/services/scheduler.ts` | 6pm daily | Real email | Yes (Phase 10.1) |
| `autoStockReport` | `server/src/services/scheduler.ts` | Mon 8am | Real email | Yes (Phase 10.1) |
| Daily Snapshot | `server/src/services/snapshotScheduler.ts` | 7am daily | No — internal write only | No (by design — no external action to gate) |
| Alert Observation | `server/src/services/alertObservationScheduler.ts` | hourly | No — internal write only | No (by design, same reasoning) |

Confirmed unchanged from Phase 10.1/12 — no scheduler behavior was modified this phase beyond the new lock check wrapping all 3 start calls (see below).

## The 5 required questions, answered

1. **Can duplicate scheduler processes run?** Before this phase: yes, with no protection at all beyond an in-process `started` boolean per scheduler file (which only prevents the SAME process from calling its own start function twice — it does nothing across two separate OS processes). This phase adds a same-machine guard (below) that closes the two-processes-on-one-machine case; it does not and cannot address two processes on two different machines.
2. **Can importing a module start a scheduler?** Before this phase: yes — importing `index.ts` (the old single-file version) would start all 3 schedulers as a side effect. After Part 1's `app.ts`/`index.ts` split: no — confirmed by direct test (see `PHASE14_EXPRESS_ARCHITECTURE_AUDIT.md`) that importing `app.ts` starts zero schedulers, and no test in this project ever imports `index.ts`.
3. **Can tests accidentally start cron jobs?** No, confirmed — every Express test (Phase 13 and Phase 14) imports either `src/app.ts` or an individual router/service file directly, never `src/index.ts`. `services.scheduler.test.ts` (Phase 13) exercises the Kill-Switch gate via `runJobNow()` directly, never via `startScheduler()`, so no real `cron.schedule()` registration ever happens during any test run.
4. **Does the Kill Switch work correctly?** Yes — re-confirmed by the existing Phase 13 `services.scheduler.test.ts` suite (unchanged, still passing: kill-switch-active → skip with zero send; inactive → runs; zero alerts → no send even when the check passes; the check itself erroring → fails open). No scheduler logic was modified this phase.
5. **Can scheduler startup be isolated?** Yes — now cleanly isolated to `index.ts`'s `listen()` callback only, and additionally gated by the new same-machine lock (below).

## Duplicate Scheduler Protection — implemented, explicitly scoped

**What was built**: `server/src/services/schedulerLock.ts` — a PID-file-based guard. On startup, `index.ts` calls `acquireSchedulerLock()` before starting any scheduler:
- If no lock file exists, or it names a PID that is no longer alive (a previous process crashed or was killed without cleanup), this process writes its own PID and proceeds to start all 3 schedulers.
- If the lock file names a PID that is still alive, this process **skips starting any scheduler** — but the HTTP server still starts and serves requests completely normally. A failed lock acquisition is never treated as fatal.
- If the filesystem itself is unavailable (permissions, read-only disk), the check fails open (proceeds to start schedulers anyway) — the same fail-open philosophy already established for the Kill Switch's own connectivity check (Phase 10.1).

**What this is explicitly NOT**: this is not distributed locking, and it does not solve multi-server deployments. It is a same-machine, PID-file mechanism — it only prevents two Node processes running on the SAME machine from both scheduling the same cron jobs. If this project is ever deployed across multiple separate hosts, each host's own local lock file provides no coordination with the others, and each would independently start its own schedulers. That remains genuinely unsolved and is documented as a known limitation, not silently assumed to be fixed.

## Live verification performed

Two real Express processes were started on the same machine (ports 4000 and 4001, via `SERVER_PORT` override) against a real FastAPI instance:
- **Instance 1** (first to start): acquired the lock, started all 3 schedulers (confirmed via the exact same startup log lines as always) and continued serving HTTP normally.
- **Instance 2** (started while instance 1 was still running): logged `[schedulerLock] Another process on this machine already holds the scheduler lock — skipping scheduler startup here...` and started **zero** schedulers, while still responding `200 {"status":"ok"}` on `/health` — proving the HTTP server itself was completely unaffected.
- Both instances were then force-killed (Windows requires forceful termination for this class of child process — a plain `taskkill` without `/F` was refused by the OS, confirming Node's graceful `SIGTERM`/`SIGINT` exit handlers are not reliably reachable via this project's process-launch pattern on this platform; documented as a real, observed platform limitation, not assumed).
- A **third** instance was then started fresh: it found the stale lock file (naming the now-dead PID of instance 1), correctly identified the PID as no longer alive, reclaimed the lock, wrote its own PID, and started all 3 schedulers normally — confirming the stale-lock-recovery path works in practice, not just in the unit tests.
- The test lock file was removed after verification; no real email was sent by any of the 3 instances during this test (all ran with real Gmail/WhatsApp credentials present in `.env`, but the Kill Switch and the jobs' own scheduled times — none of which coincided with the live test window — meant no job actually fired during the verification).

## What remains a known limitation

- Multi-server (multiple separate hosts) deployments are not protected — documented, not solved, per explicit instruction.
- Graceful shutdown-triggered lock cleanup (`process.on("exit")`) could not be verified to reliably fire on this Windows environment for this project's process-launch pattern — the stale-lock reclaim path is the one that actually matters in practice here, and it is verified working.

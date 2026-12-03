import app from "./app";
import { env } from "./config/env";
import { startScheduler } from "./services/scheduler";
import { startSnapshotScheduler } from "./services/snapshotScheduler";
import { startAlertObservationScheduler } from "./services/alertObservationScheduler";
import { catchUpTallyIngestionIfNeeded, startTallyIngestionScheduler } from "./services/tallyIngestionScheduler";
import { catchUpStockMasterSyncIfNeeded, startStockMasterSyncScheduler } from "./services/stockMasterSyncScheduler";
import { catchUpMasterDataSyncIfNeeded, startMasterDataSyncScheduler } from "./services/masterDataSyncScheduler";
import { startDataIngestionScheduler } from "./services/dataIngestionScheduler";
import { startDailyReportScheduler } from "./services/dailyReportScheduler";
import { startQuotationFollowupScheduler } from "./services/quotationFollowupScheduler";
import { startCollectionFollowupScheduler } from "./services/collectionFollowupScheduler";
import { startMorningBriefingScheduler } from "./services/morningBriefingScheduler";
import { startBusinessReportDigestScheduler } from "./services/businessReportDigestScheduler";
import { startStockManagerEmailFetchScheduler } from "./services/stockManagerEmailFetchScheduler";
import { startTenderDeadlineReminderScheduler } from "./services/tenderDeadlineReminderScheduler";
import { acquireSchedulerLock, releaseSchedulerLock } from "./services/schedulerLock";
import { handleUncaughtException, handleUnhandledRejection } from "./services/crashHandlers";

// Phase 14, Part 1 — this file is now responsible ONLY for starting the
// real process: binding the port and starting the 3 real cron schedulers.
// The Express app itself (creation, middleware, routes) lives in app.ts,
// which has zero side effects on import — safe for a test to import
// directly. Production behavior is unchanged: this still runs exactly the
// same app.listen() call with exactly the same callback, in the same
// process, at the same point in startup, as before this split.
const server = app.listen(env.serverPort, env.serverBindHost, () => {
  console.log(`Express API listening on http://${env.serverBindHost}:${env.serverPort}`);

  // Phase 14, Part 3 — same-machine duplicate-scheduler guard (not
  // distributed locking, does not cover multi-server deployments — see
  // PHASE14_SCHEDULER_SAFETY_AUDIT.md). If another live process on this
  // machine already holds the lock, this process still serves HTTP
  // normally, it just doesn't also start the cron jobs.
  if (acquireSchedulerLock()) {
    startScheduler();
    startSnapshotScheduler();
    startAlertObservationScheduler();
    startTallyIngestionScheduler();
    startStockMasterSyncScheduler();
    startMasterDataSyncScheduler();
    startDataIngestionScheduler();
    startDailyReportScheduler();
    startQuotationFollowupScheduler();
    startCollectionFollowupScheduler();
    startMorningBriefingScheduler();
    startBusinessReportDigestScheduler();
    startStockManagerEmailFetchScheduler();
    startTenderDeadlineReminderScheduler();

    // Fix, 2026-11-26 — tallyIngestion and stockMasterSync share one
    // Tally-connection lock (agent_core.tally_history.sync_run_status).
    // Each scheduler used to fire its own startup catch-up independently
    // (both racing to grab the lock the moment FastAPI became healthy);
    // now each exposes an awaitable catchUp*IfNeeded() instead, and THIS
    // is the one place that sequences them — stockMasterSync's catch-up
    // runs to completion first, then tallyIngestion's — so startup never
    // races them against each other. A regular (non-startup) cron-tick
    // overlap between their now 15-minutes-apart schedules is still
    // possible if one run genuinely takes longer than that; that case is
    // handled separately by retryUntilLockFree() inside each job itself
    // (queue-and-retry, not a race).
    //
    // masterDataSync (added 2026-12-04) shares the SAME lock — sequenced
    // between the other two's catch-ups, same reasoning.
    void (async () => {
      await catchUpStockMasterSyncIfNeeded();
      await catchUpMasterDataSyncIfNeeded();
      await catchUpTallyIngestionIfNeeded();
    })();
  } else {
    console.warn(
      "[schedulerLock] Another process on this machine already holds the scheduler lock — " +
        "skipping scheduler startup here to avoid duplicate cron jobs. This server will still " +
        "serve HTTP requests normally."
    );
  }
});

// Production Readiness Remediation (PRODUCTION_READINESS_AUDIT.md R1,
// CRITICAL) — this process had NO global unhandledRejection/
// uncaughtException handler. Express 4 does not auto-forward an async
// route handler's rejection to error middleware (that's an Express 5
// behavior this app does not have), and Node 15+'s default action for a
// truly unhandled promise rejection is to crash the entire process — for
// every concurrent user, not just the one request that triggered it. A
// real, demonstrated gap of this kind existed at
// server/src/routes/scheduler.routes.ts (fixed alongside this change).
// The actual handler logic lives in services/crashHandlers.ts (unit
// tested there — this file has real side effects on import, so it is
// never imported directly by a test, same reasoning as the existing
// app.ts/index.ts split).
process.on("unhandledRejection", (reason: unknown) => handleUnhandledRejection(reason));
process.on("uncaughtException", (err: Error) => handleUncaughtException(err, server));

process.on("exit", () => releaseSchedulerLock());
process.on("SIGINT", () => process.exit());
process.on("SIGTERM", () => process.exit());

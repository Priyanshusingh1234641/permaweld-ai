import app from "./app";
import { env } from "./config/env";
import { startScheduler } from "./services/scheduler";
import { startSnapshotScheduler } from "./services/snapshotScheduler";
import { startAlertObservationScheduler } from "./services/alertObservationScheduler";
import { startTallyIngestionScheduler } from "./services/tallyIngestionScheduler";
import { startDataIngestionScheduler } from "./services/dataIngestionScheduler";
import { startDailyReportScheduler } from "./services/dailyReportScheduler";
import { startQuotationFollowupScheduler } from "./services/quotationFollowupScheduler";
import { startCollectionFollowupScheduler } from "./services/collectionFollowupScheduler";
import { acquireSchedulerLock, releaseSchedulerLock } from "./services/schedulerLock";

// Phase 14, Part 1 — this file is now responsible ONLY for starting the
// real process: binding the port and starting the 3 real cron schedulers.
// The Express app itself (creation, middleware, routes) lives in app.ts,
// which has zero side effects on import — safe for a test to import
// directly. Production behavior is unchanged: this still runs exactly the
// same app.listen() call with exactly the same callback, in the same
// process, at the same point in startup, as before this split.
app.listen(env.serverPort, () => {
  console.log(`Express API listening on http://localhost:${env.serverPort}`);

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
    startDataIngestionScheduler();
    startDailyReportScheduler();
    startQuotationFollowupScheduler();
    startCollectionFollowupScheduler();
  } else {
    console.warn(
      "[schedulerLock] Another process on this machine already holds the scheduler lock — " +
        "skipping scheduler startup here to avoid duplicate cron jobs. This server will still " +
        "serve HTTP requests normally."
    );
  }
});

process.on("exit", () => releaseSchedulerLock());
process.on("SIGINT", () => process.exit());
process.on("SIGTERM", () => process.exit());

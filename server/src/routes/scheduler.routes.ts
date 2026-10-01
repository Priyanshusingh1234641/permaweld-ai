import { Router } from "express";
import { requireAuth, requireMd } from "../middleware/auth";
import { getSchedulerStatus, runJobNow } from "../services/scheduler";
import { getSnapshotSchedulerStatus } from "../services/snapshotScheduler";
import { getTallyIngestionSchedulerStatus } from "../services/tallyIngestionScheduler";
import { getAlertObservationSchedulerStatus } from "../services/alertObservationScheduler";
import { getDataIngestionSchedulerStatus } from "../services/dataIngestionScheduler";
import { getDailyReportSchedulerStatus } from "../services/dailyReportScheduler";
import { getQuotationFollowupSchedulerStatus } from "../services/quotationFollowupScheduler";
import { getCollectionFollowupSchedulerStatus } from "../services/collectionFollowupScheduler";

const router = Router();
router.use(requireAuth);

// requireMd is the shared middleware/auth.ts implementation (Phase 14, Part 4
// — consolidated from 4 identical duplicate copies).

router.get("/status", requireMd, (_req, res) => {
  res.json(getSchedulerStatus());
});

// Phase 63 — closes a real audit finding: this server registers 8
// separate, isolated cron schedulers at boot (server/src/index.ts), but 5
// of their own getXSchedulerStatus() functions were never imported by any
// route — real, correct status, orphaned from any visible surface. This
// endpoint is PURELY ADDITIVE read-only aggregation: no new scheduler, no
// new store, every status function below already existed and already
// ran — it was only ever unreachable.
//
// One uniform shape per entry: {key, label, schedule, status: {lastRun,
// lastResult?, lastError?, ...}}. getSchedulerStatus() (the original 3-job
// "core" scheduler) is the one exception to "one file = one job" — its
// own `status` is a Record of 3 named jobs under one shared-ish schedule
// map, so it is flattened into 3 separate entries here rather than forced
// awkwardly into the single-job shape every other scheduler already has.
router.get("/status/all", requireMd, (_req, res) => {
  const core = getSchedulerStatus(); // { schedule: Record<job, cron>, status: Record<job, JobStatus> }
  const coreJobs = Object.keys(core.status).map((job) => ({
    key: `core.${job}`,
    label: job.replace(/([a-z])([A-Z])/g, "$1 $2"),
    schedule: (core.schedule as Record<string, string>)[job],
    status: core.status[job],
  }));

  res.json({
    jobs: [
      ...coreJobs,
      { key: "snapshot", label: "Daily Snapshot", ...getSnapshotSchedulerStatus() },
      { key: "tallyIngestion", label: "Tally Ingestion", ...getTallyIngestionSchedulerStatus() },
      { key: "alertObservation", label: "Alert Observation (Phase 9/61 critical alerts)", ...getAlertObservationSchedulerStatus() },
      { key: "dataIngestion", label: "Data Ingestion", ...getDataIngestionSchedulerStatus() },
      { key: "dailyReport", label: "Daily Business Report (Phase 57)", ...getDailyReportSchedulerStatus() },
      { key: "quotationFollowup", label: "Quotation Follow-up (Phase 58)", ...getQuotationFollowupSchedulerStatus() },
      { key: "collectionFollowup", label: "Collection Follow-up (Phase 59)", ...getCollectionFollowupSchedulerStatus() },
    ],
  });
});

// Production Readiness Remediation (PRODUCTION_READINESS_AUDIT.md R1) —
// this handler previously had no try/catch and no `next` parameter. It
// was low-*practical*-risk today because runJobNow()'s own internals
// already catch a job's own failure (server/src/services/scheduler.ts),
// but it had zero defense-in-depth against runJobNow() itself throwing
// for any other reason, or a future change to its contract — the one
// gap this whole codebase's global unhandledRejection/uncaughtException
// handler (server/src/index.ts) exists to catch. Routed through the
// standard next(err) -> errorHandler path like every other route now.
router.post("/run/:job", requireMd, async (req, res, next) => {
  try {
    const ok = await runJobNow(req.params.job);
    if (!ok) return res.status(400).json({ error: "Unknown job" });
    res.json({ status: "ok" });
  } catch (err) {
    next(err);
  }
});

export default router;

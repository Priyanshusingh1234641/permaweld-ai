import { Router } from "express";
import { z } from "zod";
import { requireAuth, requireMd } from "../middleware/auth";
import { validate } from "../middleware/validate";
import { listSchedules, setScheduleOverride, clearScheduleOverride } from "../config/scheduleConfig";
import { getSchedulerStatus, runJobNow } from "../services/scheduler";
import { getSnapshotSchedulerStatus, runSnapshotJobNow } from "../services/snapshotScheduler";
import { getTallyIngestionSchedulerStatus, runTallyIngestionJobNow } from "../services/tallyIngestionScheduler";
import { getStockMasterSyncSchedulerStatus, runStockMasterSyncJobNow } from "../services/stockMasterSyncScheduler";
import { getMasterDataSyncSchedulerStatus, runMasterDataSyncJobNow } from "../services/masterDataSyncScheduler";
import { getAlertObservationSchedulerStatus, runObservationJobNow } from "../services/alertObservationScheduler";
import { getDataIngestionSchedulerStatus, runDataIngestionJobNow } from "../services/dataIngestionScheduler";
import { getDailyReportSchedulerStatus, runDailyReportTickNow } from "../services/dailyReportScheduler";
import { getQuotationFollowupSchedulerStatus, runQuotationFollowUpSweepNow } from "../services/quotationFollowupScheduler";
import { getCollectionFollowupSchedulerStatus, runCollectionFollowUpSweepNow } from "../services/collectionFollowupScheduler";
import { getStockManagerEmailFetchSchedulerStatus, runStockManagerEmailFetchJobNow } from "../services/stockManagerEmailFetchScheduler";
import { getTenderDeadlineReminderSchedulerStatus, runTenderDeadlineReminderSweepNow } from "../services/tenderDeadlineReminderScheduler";
// MASTER TASK v4, Phase 8 — found missing while centralizing
// schedules: both real, already-running schedulers (carrying two of
// the task's own named default schedule times) had no status row, no
// manual "Run Now", and could never be paused from the Automation
// Center — they called isJobEnabled() with keys that simply weren't
// registered anywhere this page or automation_config.py's own
// KNOWN_JOB_KEYS could see.
import { getMorningBriefingSchedulerStatus, runMorningBriefingJobNow } from "../services/morningBriefingScheduler";
import { getBusinessReportDigestSchedulerStatus, runBusinessReportDigestJobNow } from "../services/businessReportDigestScheduler";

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
      { key: "stockMasterSync", label: "Stock Master Sync", ...getStockMasterSyncSchedulerStatus() },
      { key: "masterDataSync", label: "Master Data Sync (ledgers/groups/stock items)", ...getMasterDataSyncSchedulerStatus() },
      { key: "alertObservation", label: "Alert Observation (Phase 9/61 critical alerts)", ...getAlertObservationSchedulerStatus() },
      { key: "dataIngestion", label: "Data Ingestion", ...getDataIngestionSchedulerStatus() },
      { key: "dailyReport", label: "Daily Business Report (Phase 57)", ...getDailyReportSchedulerStatus() },
      { key: "morningBriefing", label: "Morning Briefing", ...getMorningBriefingSchedulerStatus() },
      { key: "businessReportDigest", label: "Business Report Digest (TEST MODE outbox)", ...getBusinessReportDigestSchedulerStatus() },
      { key: "quotationFollowup", label: "Quotation Follow-up (Phase 58)", ...getQuotationFollowupSchedulerStatus() },
      { key: "collectionFollowup", label: "Collection Follow-up (Phase 59)", ...getCollectionFollowupSchedulerStatus() },
      { key: "stockManagerEmailFetch", label: "Stock Manager Email Fetch (MASTER TASK v4, Phase 0)", ...getStockManagerEmailFetchSchedulerStatus() },
      { key: "tenderDeadlineReminder", label: "Tender Deadline Reminder (MASTER TASK v4, Phase 4)", ...getTenderDeadlineReminderSchedulerStatus() },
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

// Phase 64 — manual "Run Now" for ALL 8 schedulers, keyed by the exact
// same `key` values /status/all already uses (so the Automation Center UI
// can trigger a run using the same identifier it displays status for).
// Every one of these runXJobNow() functions already existed (added by
// its own originating phase, see each scheduler file's own comment) —
// this route is the only genuinely new piece: exposing them. The
// 3 "core" jobs keep working through the pre-existing /run/:job above
// too (unchanged, still used by the Settings page) — this is additive,
// not a replacement. Each run function already applies this phase's own
// overlap guard and enabled-check internally, so calling this while a
// cron tick is mid-run, or while the job is disabled, is already a safe,
// well-defined no-op — never a route-level concern.
const RUN_NOW_BY_KEY: Record<string, () => Promise<void>> = {
  "core.dailyAlertCheck": () => runJobNow("dailyAlertCheck").then(() => undefined),
  "core.eveningSummary": () => runJobNow("eveningSummary").then(() => undefined),
  "core.autoStockReport": () => runJobNow("autoStockReport").then(() => undefined),
  snapshot: runSnapshotJobNow,
  tallyIngestion: runTallyIngestionJobNow,
  stockMasterSync: runStockMasterSyncJobNow,
  masterDataSync: runMasterDataSyncJobNow,
  alertObservation: runObservationJobNow,
  dataIngestion: runDataIngestionJobNow,
  dailyReport: runDailyReportTickNow,
  morningBriefing: runMorningBriefingJobNow,
  businessReportDigest: runBusinessReportDigestJobNow,
  quotationFollowup: runQuotationFollowUpSweepNow,
  collectionFollowup: runCollectionFollowUpSweepNow,
  stockManagerEmailFetch: runStockManagerEmailFetchJobNow,
  tenderDeadlineReminder: runTenderDeadlineReminderSweepNow,
};

router.post("/run-job/:key", requireMd, async (req, res, next) => {
  try {
    const run = RUN_NOW_BY_KEY[req.params.key];
    if (!run) return res.status(400).json({ error: "Unknown job key" });
    await run();
    res.json({ status: "ok" });
  } catch (err) {
    next(err);
  }
});

// MASTER TASK v4, Phase 8 — "Put all schedule times in one config...
// Owner/MD can change later." These 3 routes are the only place that
// config is read/written over HTTP; they proxy directly to
// server/src/config/scheduleConfig.ts's own functions — no FastAPI
// round-trip, since that file (and the override it reads/writes) is
// entirely local to this Express process. An override takes effect on
// the NEXT RESTART of this server, not live — scheduleConfig.ts reads
// the override file once, synchronously, at module-load time, and no
// scheduler re-registers its cron.schedule() call mid-run.
router.get("/schedules", requireMd, (_req, res) => {
  res.json({ schedules: listSchedules() });
});

const scheduleSetSchema = z.object({ cron: z.string().min(1) });

router.post("/schedules/:jobKey", requireMd, validate(scheduleSetSchema), (req, res, next) => {
  try {
    setScheduleOverride(req.params.jobKey, req.body.cron);
    res.json({ status: "ok", restartRequired: true });
  } catch (err) {
    res.status(400).json({ error: err instanceof Error ? err.message : "Invalid schedule" });
  }
});

router.delete("/schedules/:jobKey", requireMd, (req, res) => {
  clearScheduleOverride(req.params.jobKey);
  res.json({ status: "ok", restartRequired: true });
});

export default router;

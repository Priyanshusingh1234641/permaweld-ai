import cron from "node-cron";
import { pyClient } from "./pyClient";

/**
 * Isolated Daily Snapshot scheduler — Smart Features Phase 2.
 *
 * Deliberately a SEPARATE file from services/scheduler.ts, with its own
 * cron registration and its own start function — it imports nothing from
 * that file and that file imports nothing from this one. The Phase 2
 * instructions explicitly required not modifying or migrating the existing
 * 3 cron jobs (dailyAlertCheck, eveningSummary, autoStockReport) or their
 * scheduling mechanism; this file shares only the `cron` and `pyClient`
 * libraries every scheduled job in this codebase already uses.
 *
 * Not routed through agent_core's kill switch / approval engine / safe
 * action framework: that chain exists to gate risky ACTIONS (messages,
 * business-record writes, payments). This job takes none of those — its
 * only write, via /daily-snapshot/capture, is an upsert into agent_core's
 * own isolated daily_snapshots.json file. It is the same risk class as
 * activity logging, which is likewise not gated by that chain. See
 * SMART_PHASE2_IMPLEMENTATION_REPORT.md's "Scheduler decision" section for
 * the full reasoning.
 *
 * Calls FastAPI directly (bypassing this server's own /api/daily-snapshot
 * route), the same way services/scheduler.ts's existing jobs call
 * `pyClient.get("/alerts")` directly rather than looping back through
 * their own Express routes. `role: "md"` here is the same internal-caller
 * convention scheduler.ts's jobs already use when calling FastAPI without
 * a real logged-in user — it identifies this as a trusted, full-authority
 * server-side caller, not a literal authenticated session.
 */
const SCHEDULE = "0 7 * * *"; // 7:00 AM daily — ahead of the existing 9:00 AM alert check

interface SnapshotJobStatus {
  lastRun: string | null;
  lastResult: "success" | "error" | null;
  lastError?: string;
  lastSnapshotDate?: string;
}

const status: SnapshotJobStatus = { lastRun: null, lastResult: null };

// Phase 26, Part 7 — a small, additive status tracker for the learning
// evidence capture step specifically, mirroring SnapshotJobStatus exactly.
// No new cron job and no change to when/how captureRecommendationEvidence
// runs — this only records what already happens. "captureActive" means
// "has ever completed a successful capture," an objective presence fact,
// never a recency/time-window claim.
interface LearningCaptureStatus {
  lastRun: string | null;
  lastResult: "success" | "error" | null;
  lastError?: string;
  lastRecordCount?: number;
  captureActive: boolean;
}

const learningCaptureStatus: LearningCaptureStatus = { lastRun: null, lastResult: null, captureActive: false };

async function captureDailySnapshot(): Promise<void> {
  const data = await pyClient.post("/daily-snapshot/capture", {
    role: "md",
    triggered_by: "scheduler",
  });
  status.lastSnapshotDate = data?.snapshot_date;
}

// Phase 23 — Continuous Learning Foundation. Reuses this same daily tick
// (rather than adding a 6th cron job) to also record real recommendation
// evidence, since /learning/evidence/capture-recommendations internally
// reuses the exact same already-dispatched agent outputs the snapshot
// capture call above is built from — no duplicate calculation, no new
// scheduler-duplication risk (still gated by this file's own single
// `started` flag and the process-level PID lock in schedulerLock.ts).
// Wrapped in its own try/catch: a learning-evidence failure must never
// mark the (more established, more critical) snapshot job as failed.
async function captureRecommendationEvidence(): Promise<void> {
  try {
    const data = await pyClient.post("/learning/evidence/capture-recommendations", {
      role: "md",
      triggered_by: "scheduler",
    });
    learningCaptureStatus.lastRun = new Date().toISOString();
    learningCaptureStatus.lastResult = "success";
    learningCaptureStatus.lastRecordCount = data?.total_recommendation_evidence;
    learningCaptureStatus.captureActive = true;
    delete learningCaptureStatus.lastError;
  } catch (err) {
    learningCaptureStatus.lastRun = new Date().toISOString();
    learningCaptureStatus.lastResult = "error";
    learningCaptureStatus.lastError = (err as Error).message;
    console.warn("[snapshotScheduler] recommendation evidence capture failed (non-fatal):", (err as Error).message);
  }
}

async function runSnapshotJob(): Promise<void> {
  try {
    await captureDailySnapshot();
    status.lastRun = new Date().toISOString();
    status.lastResult = "success";
  } catch (err: any) {
    status.lastRun = new Date().toISOString();
    status.lastResult = "error";
    status.lastError = err.message;
  }
  await captureRecommendationEvidence();
}

let started = false;

export function startSnapshotScheduler(): void {
  if (started) return;
  started = true;
  cron.schedule(SCHEDULE, () => void runSnapshotJob());
  console.log("Snapshot scheduler started: daily business snapshot (7am) — isolated from the main scheduler");
}

export function getSnapshotSchedulerStatus() {
  return { schedule: SCHEDULE, status };
}

export function getLearningCaptureStatus() {
  return { schedule: SCHEDULE, status: learningCaptureStatus };
}

export async function runSnapshotJobNow(): Promise<void> {
  await runSnapshotJob();
}

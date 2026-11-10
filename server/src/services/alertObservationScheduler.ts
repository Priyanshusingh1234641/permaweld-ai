import cron from "node-cron";
import { pyClient } from "./pyClient";
import { isJobEnabled } from "./automationConfigClient";
import { OverlapGuard, pushRunHistory } from "./automationJobGuards";
import { getScheduleFor } from "../config/scheduleConfig";

const JOB_KEY = "alertObservation";

/**
 * Isolated Alert Observation scheduler — Smart Features Phase 9 Part A.
 *
 * Mirrors snapshotScheduler.ts's own isolation exactly: a SEPARATE file
 * with its own cron registration and its own start function, importing
 * nothing from and imported by nothing in services/scheduler.ts (the 3
 * protected existing jobs — dailyAlertCheck, eveningSummary,
 * autoStockReport — are untouched, per the explicit Phase 9 instruction
 * not to modify existing protected cron jobs).
 *
 * Phase 9 Decision 1: alert history MUST keep building even when nobody
 * is logged in / the Command Center or Alert Center is never opened — so
 * this is a server-scheduled job, not client/page-visit-driven
 * observation. See ALERT_OBSERVATION_SCHEDULER.md for the full rationale
 * and the client-observed alternative that was explicitly rejected.
 *
 * Cadence: hourly ("0 * * * *") — frequent enough to give same-day
 * appear/resolve granularity, infrequent enough to add negligible extra
 * load on top of the same Excel/JSON reads the live UI's own polling
 * already performs. Documented, not hardcoded without reasoning — see
 * ALERT_OBSERVATION_SCHEDULER.md §Cadence. `agent_core.alerts.
 * alert_lifecycle_service.EXPECTED_INTERVAL_MINUTES` (60) MUST be kept in
 * sync with this constant — a mismatch would make gap detection report
 * false gaps.
 *
 * Calls FastAPI directly (bypassing this server's own Express routes),
 * the same way snapshotScheduler.ts's own captureDailySnapshot() does.
 * `role: "md"` is the same internal-caller convention every scheduled job
 * in this codebase already uses when calling FastAPI without a real
 * logged-in user — a trusted, full-authority server-side caller, not a
 * literal authenticated session. The FastAPI endpoint this calls
 * (`/agent-core/alert-lifecycle/observe`) has no Express route at all —
 * no browser client, authenticated or not, can ever reach it.
 *
 * Not routed through the Approval Engine / Kill Switch / Safe Action
 * Framework — this job never writes anything but its own isolated
 * alert_lifecycle.json file (via FastAPI), the same risk class as the
 * Daily Snapshot job and activity logging.
 *
 * MASTER TASK v4, Phase 8: schedule now sourced from the centralized
 * config, default unchanged ("0 * * * *" hourly). CAUTION if the owner
 * ever overrides this one specifically: agent_core.alerts.
 * alert_lifecycle_service.EXPECTED_INTERVAL_MINUTES (60) must be kept in
 * sync by hand — an override here does not update that Python constant,
 * and a mismatch would make gap detection report false gaps.
 */
const SCHEDULE = getScheduleFor(JOB_KEY);

interface AlertObservationJobStatus {
  lastRun: string | null;
  lastResult: "success" | "skipped" | "error" | null;
  lastReason?: string;
  lastError?: string;
  lastSummary?: {
    new: string[];
    reactivated: string[];
    resolved: string[];
    total_active: number;
    total_observed: number;
    // Phase 61 — true when this run's new/reactivated alerts included at
    // least one CRITICAL severity record and the notification email was
    // sent (agent_core/alerts/alert_lifecycle_service.py::run_observation()).
    critical_notification_sent: boolean;
  };
  history: RunHistoryEntry[];
}

interface RunHistoryEntry {
  startedAt: string;
  result: "success" | "skipped" | "error";
  reason?: string;
  error?: string;
  totalActive?: number;
}

const status: AlertObservationJobStatus = { lastRun: null, lastResult: null, history: [] };
const overlapGuard = new OverlapGuard();

async function observeAlerts(): Promise<void> {
  const data = await pyClient.post("/agent-core/alert-lifecycle/observe", { role: "md" });
  status.lastSummary = data;
}

async function runObservationJob(): Promise<void> {
  if (!overlapGuard.tryEnter()) {
    console.warn("[alertObservationScheduler] skipped — a previous observation is still running");
    return;
  }
  const now = new Date().toISOString();
  try {
    if (!(await isJobEnabled(JOB_KEY))) {
      status.lastRun = now;
      status.lastResult = "skipped";
      status.lastReason = "disabled";
      delete status.lastError;
      pushRunHistory(status.history, { startedAt: now, result: "skipped", reason: "disabled" });
      return;
    }
    await observeAlerts();
    status.lastRun = now;
    status.lastResult = "success";
    delete status.lastError;
    delete status.lastReason;
    pushRunHistory(status.history, { startedAt: now, result: "success", totalActive: status.lastSummary?.total_active });
  } catch (err: any) {
    // A failed observation must never crash the process or silently
    // pretend an observation happened — it is recorded honestly as an
    // error so PHASE9_KNOWN_LIMITATIONS.md's "observation gaps" concept
    // has real evidence to point to, and the next successful run's gap
    // detection will surface the resulting real gap.
    status.lastRun = now;
    status.lastResult = "error";
    status.lastError = err.message;
    pushRunHistory(status.history, { startedAt: now, result: "error", error: err.message });
  } finally {
    overlapGuard.exit();
  }
}

let started = false;

export function startAlertObservationScheduler(): void {
  if (started) return;
  started = true;
  cron.schedule(SCHEDULE, () => void runObservationJob());
  console.log("Alert observation scheduler started: hourly alert lifecycle observation — isolated from the main scheduler");
}

export function getAlertObservationSchedulerStatus() {
  return { schedule: SCHEDULE, status };
}

export async function runObservationJobNow(): Promise<void> {
  await runObservationJob();
}

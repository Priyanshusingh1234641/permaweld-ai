import cron from "node-cron";
import { pyClient } from "./pyClient";
import { isJobEnabled } from "./automationConfigClient";
import { OverlapGuard, pushRunHistory, shouldRunCatchUpNow, waitForFastApiHealthy, withConnectionRefusedBackoff } from "./automationJobGuards";
import { getScheduleFor } from "../config/scheduleConfig";

const JOB_KEY = "tenderDeadlineReminder";

/**
 * Isolated Tender Deadline Reminder scheduler — MASTER TASK v4, Phase 4.
 *
 * A SEPARATE file from every other scheduler, following the exact
 * isolation pattern the existing schedulers already use. Runs once
 * daily at 09:15 by default, now sourced from the centralized schedule
 * config (MASTER TASK v4, Phase 8) and calls the same idempotent
 * `/tender/deadlines/run-reminder-sweep` a manual "Run Now" would call.
 * In-app only, never email/WhatsApp — the sweep's own
 * agent_core.tender_parser.deadline_reminders module has no sending code
 * path at all, only the existing internal cross-desk notification
 * channel (deduped per draft/deadline-type/day, so a missed tick, a
 * restart, or two overlapping ticks never double-notify for the same
 * day).
 */
const SCHEDULE = getScheduleFor(JOB_KEY);

interface SweepResult {
  status: "completed";
  notifications_sent: string[];
}

interface RunHistoryEntry {
  startedAt: string;
  result: "completed" | "skipped" | "error";
  reason?: string;
  error?: string;
  notificationsSentCount?: number;
}

interface TenderDeadlineReminderSchedulerStatus {
  lastRun: string | null;
  lastResult: "completed" | "skipped" | "error" | null;
  lastReason?: string;
  lastError?: string;
  lastNotificationsSentCount?: number;
  history: RunHistoryEntry[];
}

const status: TenderDeadlineReminderSchedulerStatus = { lastRun: null, lastResult: null, history: [] };
const overlapGuard = new OverlapGuard();

async function runTenderDeadlineReminderSweep(): Promise<void> {
  if (!overlapGuard.tryEnter()) {
    console.warn("[tenderDeadlineReminderScheduler] skipped — a previous sweep is still running");
    return;
  }
  const now = new Date().toISOString();
  status.lastRun = now;
  try {
    if (!(await isJobEnabled(JOB_KEY))) {
      status.lastResult = "skipped";
      status.lastReason = "disabled";
      delete status.lastError;
      pushRunHistory(status.history, { startedAt: now, result: "skipped", reason: "disabled" });
      return;
    }
    const result = await pyClient.post<SweepResult>("/tender/deadlines/run-reminder-sweep", {});
    status.lastResult = result.status;
    status.lastNotificationsSentCount = result.notifications_sent?.length ?? 0;
    delete status.lastError;
    pushRunHistory(status.history, {
      startedAt: now,
      result: result.status,
      notificationsSentCount: result.notifications_sent?.length ?? 0,
    });
  } catch (err: any) {
    status.lastResult = "error";
    status.lastError = err.message;
    pushRunHistory(status.history, { startedAt: now, result: "error", error: err.message });
    console.warn("[tenderDeadlineReminderScheduler] sweep failed (isolated, non-fatal to other jobs):", err.message);
  } finally {
    overlapGuard.exit();
  }
}

let started = false;

export function startTenderDeadlineReminderScheduler(): void {
  if (started) return;
  started = true;
  cron.schedule(SCHEDULE, () => void runTenderDeadlineReminderSweep());

  // Real-world finding, 2026-11-11: node-cron's own tick loop missed
  // every slot for hours that day (confirmed via its own "missed
  // execution" warnings), including this job's own 9:15am run — and
  // node-cron never catches up a missed tick on its own. The real sweep
  // is deduped per draft/deadline-type/day (see this file's own
  // docstring), so a late or repeated call is always safe — a one-time
  // startup catch-up closes the gap instead of silently waiting until
  // tomorrow.
  if (shouldRunCatchUpNow(SCHEDULE, new Date())) {
    console.log("[tenderDeadlineReminderScheduler] today's 9:15am slot already passed — running a one-time startup catch-up");
    void waitForFastApiHealthy().then(() => withConnectionRefusedBackoff(async () => {
      await runTenderDeadlineReminderSweep();
      return { connectionRefused: status.lastError?.includes("ECONNREFUSED") ?? false };
    }));
  }

  console.log("Tender deadline reminder scheduler started: daily 9:15am sweep — isolated from other schedulers");
}

export function getTenderDeadlineReminderSchedulerStatus() {
  return { schedule: SCHEDULE, status };
}

export async function runTenderDeadlineReminderSweepNow(): Promise<void> {
  await runTenderDeadlineReminderSweep();
}

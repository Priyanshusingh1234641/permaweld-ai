import cron from "node-cron";
import { pyClient } from "./pyClient";
import { isJobEnabled } from "./automationConfigClient";
import { OverlapGuard, pushRunHistory } from "./automationJobGuards";
import { getScheduleFor } from "../config/scheduleConfig";

const JOB_KEY = "quotationFollowup";

/**
 * Isolated Quotation Follow-up scheduler — Phase 58.
 *
 * A SEPARATE file from every other scheduler, following the exact
 * isolation pattern already established (own cron registration, own
 * start function, own status object). PID lock: reuses schedulerLock.ts
 * — this file adds no lock of its own; index.ts starts it only inside
 * the same `if (acquireSchedulerLock())` block as every other scheduler
 * (Section 6/8: "only one active instance").
 *
 * Runs every hour and calls the same `/quotation-followup/sweep` real
 * idempotent sweep the manual "Sweep Now" button calls
 * (fastapi_service.services.quotation_followup_service.sweep_now) —
 * Kill-Switch-gated and idempotent server-side (a quotation already
 * marked non-PENDING, or with an already-open follow-up task, is a real
 * no-op on every subsequent tick), so a missed tick, a restart, or two
 * overlapping ticks can never duplicate a task or a notification.
 *
 * Section 6: "Do not automatically send customer-facing email, WhatsApp
 * or other external messages." This scheduler — like the service it
 * calls — only ever produces internal cross-desk notifications and
 * internal follow-up tasks. It has no email/WhatsApp sending code at
 * all, structurally, not merely by configuration.
 */
const SCHEDULE = getScheduleFor(JOB_KEY); // default: hourly, on the hour

interface SweepResult {
  status: "completed" | "skipped";
  reason?: string;
  expired: string[];
  tasks_created: string[];
  notifications_sent: string[];
}

interface RunHistoryEntry {
  startedAt: string;
  result: "completed" | "skipped" | "error";
  reason?: string;
  error?: string;
  expiredCount?: number;
  tasksCreatedCount?: number;
}

interface QuotationFollowUpSchedulerStatus {
  lastRun: string | null;
  lastResult: "completed" | "skipped" | "error" | null;
  lastReason?: string;
  lastError?: string;
  lastExpiredCount?: number;
  lastTasksCreatedCount?: number;
  history: RunHistoryEntry[];
}

const status: QuotationFollowUpSchedulerStatus = { lastRun: null, lastResult: null, history: [] };
const overlapGuard = new OverlapGuard();

async function runQuotationFollowUpSweep(): Promise<void> {
  if (!overlapGuard.tryEnter()) {
    console.warn("[quotationFollowupScheduler] skipped — a previous sweep is still running");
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
    const result = await pyClient.post<SweepResult>("/quotation-followup/sweep", {
      role: "md",
      username: "scheduler",
      triggered_by: "scheduler",
    });
    status.lastResult = result.status;
    status.lastReason = result.reason;
    status.lastExpiredCount = result.expired?.length ?? 0;
    status.lastTasksCreatedCount = result.tasks_created?.length ?? 0;
    delete status.lastError;
    pushRunHistory(status.history, {
      startedAt: now,
      result: result.status,
      reason: result.reason,
      expiredCount: result.expired?.length ?? 0,
      tasksCreatedCount: result.tasks_created?.length ?? 0,
    });
  } catch (err: any) {
    status.lastResult = "error";
    status.lastError = err.message;
    pushRunHistory(status.history, { startedAt: now, result: "error", error: err.message });
    console.warn("[quotationFollowupScheduler] sweep failed (isolated, non-fatal to other jobs):", err.message);
  } finally {
    overlapGuard.exit();
  }
}

let started = false;

export function startQuotationFollowupScheduler(): void {
  if (started) return;
  started = true;
  cron.schedule(SCHEDULE, () => void runQuotationFollowUpSweep());
  console.log("Quotation follow-up scheduler started: hourly expiry/task sweep — isolated from other schedulers");
}

export function getQuotationFollowupSchedulerStatus() {
  return { schedule: SCHEDULE, status };
}

export async function runQuotationFollowUpSweepNow(): Promise<void> {
  await runQuotationFollowUpSweep();
}

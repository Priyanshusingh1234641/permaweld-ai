import cron from "node-cron";
import { pyClient } from "./pyClient";
import { isJobEnabled } from "./automationConfigClient";
import { OverlapGuard, pushRunHistory } from "./automationJobGuards";

const JOB_KEY = "dailyReport";

/**
 * Isolated Daily Business Report scheduler — Phase 57.
 *
 * A SEPARATE file from services/scheduler.ts and the other isolated
 * schedulers (snapshotScheduler.ts, tallyIngestionScheduler.ts,
 * dataIngestionScheduler.ts), following the exact isolation pattern those
 * already established. PID lock: reuses schedulerLock.ts — this file
 * adds no lock of its own; index.ts starts it only inside the same
 * `if (acquireSchedulerLock())` block as every other scheduler.
 *
 * Unlike the other schedulers, the daily report's send time is
 * MD-configurable at runtime (Section 7: "Default send time: 9:00 AM...
 * Configurable recipient email"), so this does NOT register a single
 * fixed cron expression the way the other schedulers do. Instead it ticks
 * every 5 minutes and asks: "has the configured send_time (in the
 * configured timezone) arrived, and have we not already delivered today?"
 * — the real idempotency check happens server-side
 * (fastapi_service.services.daily_report_service.send_daily_report(),
 * via the delivery log), so a missed tick, a restart, or two overlapping
 * ticks can never cause a duplicate send; they just find the delivery
 * already recorded and skip. This also makes the schedule persistent
 * across restarts "for free" — there is no in-memory schedule state to
 * lose, only the real current time and the real persisted delivery log.
 *
 * Section 10: "Keep live delivery disabled by default" — the tick calls
 * the same `/daily-report/send` endpoint the MD's own "Send Now"/test-send
 * button calls, which itself checks the Kill Switch and the `enabled`
 * config flag before ever attempting a real send — this file contains no
 * safety logic of its own to duplicate or drift from that.
 */
const TICK_SCHEDULE = "*/5 * * * *"; // every 5 minutes — checks whether it's time yet

interface RunHistoryEntry {
  startedAt: string;
  result: "sent" | "skipped" | "error" | "not_due";
  reason?: string;
  error?: string;
}

interface DailyReportSchedulerStatus {
  lastTick: string | null;
  lastTriggerAttempt: string | null;
  lastResult: "sent" | "skipped" | "error" | "not_due" | null;
  lastReason?: string;
  lastError?: string;
  history: RunHistoryEntry[];
}

const status: DailyReportSchedulerStatus = {
  lastTick: null,
  lastTriggerAttempt: null,
  lastResult: null,
  history: [],
};
const overlapGuard = new OverlapGuard();

interface DailyReportConfig {
  enabled: boolean;
  send_time: string; // "HH:MM"
  timezone: string;
}

function nowInTimezone(timezone: string): { hh: number; mm: number; dateStr: string } {
  // Asia/Kolkata is the only timezone this feature promises to support
  // correctly (Section 6/7's own requirement) — a fixed UTC+5:30 offset,
  // no DST, so this never depends on the host machine's local timezone or
  // an external tz database. Any other configured value falls back to
  // this same fixed offset rather than silently using host-local time.
  const offsetMinutes = 5 * 60 + 30;
  const nowUtc = new Date();
  const shifted = new Date(nowUtc.getTime() + offsetMinutes * 60 * 1000);
  return {
    hh: shifted.getUTCHours(),
    mm: shifted.getUTCMinutes(),
    dateStr: shifted.toISOString().slice(0, 10),
  };
}

function isDue(config: DailyReportConfig): boolean {
  const [targetH, targetM] = (config.send_time || "09:00").split(":").map((v) => parseInt(v, 10));
  const { hh, mm } = nowInTimezone(config.timezone || "Asia/Kolkata");
  const nowMinutes = hh * 60 + mm;
  const targetMinutes = (targetH || 9) * 60 + (targetM || 0);
  // Due for the entire 5-minute window starting at the target time — the
  // idempotency check server-side means firing on every tick within that
  // window is safe (it will just find "already sent" after the first).
  return nowMinutes >= targetMinutes && nowMinutes < targetMinutes + 5;
}

async function runDailyReportTick(): Promise<void> {
  if (!overlapGuard.tryEnter()) {
    console.warn("[dailyReportScheduler] skipped — a previous tick is still running");
    return;
  }
  const now = new Date().toISOString();
  status.lastTick = now;
  try {
    // Phase 64 — the automation-level enable/disable (Automation Center),
    // deliberately checked BEFORE and separately from the pre-existing,
    // daily-report-FEATURE-specific `config.enabled` below — two distinct
    // layers: this one is "should the recurring tick run at all," the
    // other is "is daily reporting itself configured to send." Both must
    // say yes for a report to go out.
    if (!(await isJobEnabled(JOB_KEY))) {
      status.lastResult = "skipped";
      status.lastReason = "disabled via Automation Center";
      delete status.lastError;
      pushRunHistory(status.history, { startedAt: now, result: "skipped", reason: "disabled via Automation Center" });
      return;
    }
    const config = await pyClient.get<DailyReportConfig>("/daily-report/config", { role: "md" });
    if (!config.enabled) {
      status.lastResult = "not_due";
      status.lastReason = "Daily reporting is disabled in configuration.";
      pushRunHistory(status.history, { startedAt: now, result: "not_due", reason: status.lastReason });
      return;
    }
    if (!isDue(config)) {
      status.lastResult = "not_due";
      delete status.lastReason;
      pushRunHistory(status.history, { startedAt: now, result: "not_due" });
      return;
    }

    status.lastTriggerAttempt = now;
    const result = await pyClient.post<{ status: string; reason?: string }>("/daily-report/send", {
      role: "md",
      username: "scheduler",
      triggered_by: "scheduler",
    });

    if (result.status === "completed") {
      status.lastResult = "sent";
      delete status.lastError;
      pushRunHistory(status.history, { startedAt: now, result: "sent" });
    } else {
      status.lastResult = "skipped";
      status.lastReason = result.reason;
      pushRunHistory(status.history, { startedAt: now, result: "skipped", reason: result.reason });
    }
  } catch (err: any) {
    status.lastResult = "error";
    status.lastError = err.message;
    pushRunHistory(status.history, { startedAt: now, result: "error", error: err.message });
    console.warn("[dailyReportScheduler] tick failed (isolated, non-fatal to other jobs):", err.message);
  } finally {
    overlapGuard.exit();
  }
}

let started = false;

export function startDailyReportScheduler(): void {
  if (started) return;
  started = true;
  cron.schedule(TICK_SCHEDULE, () => void runDailyReportTick());
  console.log("Daily report scheduler started: checks every 5 minutes for the configured send time — isolated from other schedulers");
}

export function getDailyReportSchedulerStatus() {
  return { schedule: TICK_SCHEDULE, status };
}

export async function runDailyReportTickNow(): Promise<void> {
  await runDailyReportTick();
}

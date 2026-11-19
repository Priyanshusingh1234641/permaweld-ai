import cron from "node-cron";
import { pyClient } from "./pyClient";
import { isJobEnabled } from "./automationConfigClient";
import { OverlapGuard, pushRunHistory, shouldRunCatchUpNow, waitForFastApiHealthy, withConnectionRefusedBackoff } from "./automationJobGuards";
import { getScheduleFor } from "../config/scheduleConfig";

const JOB_KEY = "stockManagerEmailFetch";

/**
 * MASTER TASK v4, Phase 0 — read-only mailbox fetch for the stock
 * manager's daily Excel report (manju@permaweld.com), run from the
 * EXISTING app scheduler (not Windows Task Scheduler), per the task's
 * own instruction. Two cron triggers calling the SAME idempotent job
 * function:
 *   - 10:30 IST, Monday-Saturday — the main run.
 *   - 12:30 IST, Monday-Saturday — a retry, only useful if the 10:30
 *     run found nothing (the report hadn't arrived yet).
 *
 * Idempotent and never auto-imports the historical backlog: the real
 * work (agent_core.stock_manager_reports.email_ingest.
 * run_scheduled_fetch()) scopes its IMAP search to "since the last
 * successfully-searched date", defaulting to TODAY on a first-ever
 * run — the ~171 historical emails already in the mailbox before this
 * feature went live are never bulk-imported just because this
 * scheduler started running.
 *
 * Supersedes scripts/stock_manager_email_fetch.py (the earlier,
 * disabled Windows-Task-Scheduler path) for the now-enabled case — that
 * script is left in place, unused, as the STEP 3 fallback this phase's
 * own instruction never asked to delete.
 *
 * Read-only / TEST MODE throughout, structurally: this scheduler only
 * ever calls POST /stock-manager-reports/email-fetch, which wraps
 * run_scheduled_fetch() — a read-only IMAP fetch (never deletes, moves,
 * or marks an email) feeding the SAME ingest_report() the upload page
 * and folder watcher use. There is no code path from this file to any
 * email/WhatsApp send. Not routed through the Kill Switch / Approval
 * Engine — same risk class as snapshotScheduler.ts's daily capture (a
 * read + a local stock-report-store write, never an external message
 * or a Tally write).
 */
const MAIN_SCHEDULE = getScheduleFor(JOB_KEY); // default: 10:30 AM, Monday-Saturday
const RETRY_SCHEDULE = getScheduleFor("stockManagerEmailFetchRetry"); // default: 12:30 PM retry, same days

interface RunHistoryEntry {
  startedAt: string;
  trigger: "main" | "retry" | "manual" | "catchup";
  result: "success" | "skipped" | "error";
  reason?: string;
  error?: string;
  todaysReportReceived?: boolean;
}

interface StockManagerEmailFetchJobStatus {
  lastRun: string | null;
  lastResult: "success" | "skipped" | "error" | null;
  lastReason?: string;
  lastError?: string;
  lastTodaysReportReceived?: boolean;
  history: RunHistoryEntry[];
}

const status: StockManagerEmailFetchJobStatus = { lastRun: null, lastResult: null, history: [] };
const overlapGuard = new OverlapGuard();

interface EmailFetchResponse {
  status: "OK" | "disabled" | "error";
  reason?: string;
  todays_report_received?: boolean;
}

async function runStockManagerEmailFetchJob(trigger: "main" | "retry" | "manual" | "catchup"): Promise<void> {
  if (!overlapGuard.tryEnter()) {
    console.warn(`[stockManagerEmailFetchScheduler] skipped (${trigger}) — a previous run is still in progress`);
    return;
  }
  const now = new Date().toISOString();
  try {
    if (!(await isJobEnabled(JOB_KEY))) {
      status.lastRun = now;
      status.lastResult = "skipped";
      status.lastReason = "disabled";
      delete status.lastError;
      pushRunHistory(status.history, { startedAt: now, trigger, result: "skipped", reason: "disabled" });
      return;
    }
    const data = await pyClient.post<EmailFetchResponse>("/stock-manager-reports/email-fetch?role=md", {});
    status.lastRun = now;
    status.lastTodaysReportReceived = data.todays_report_received;

    if (data.status === "disabled") {
      status.lastResult = "skipped";
      status.lastReason = "EMAIL_INGEST_ENABLED is not true";
      delete status.lastError;
      pushRunHistory(status.history, { startedAt: now, trigger, result: "skipped", reason: status.lastReason, todaysReportReceived: data.todays_report_received });
      return;
    }
    if (data.status === "error") {
      status.lastResult = "error";
      status.lastError = data.reason;
      pushRunHistory(status.history, { startedAt: now, trigger, result: "error", error: data.reason, todaysReportReceived: data.todays_report_received });
      return;
    }
    status.lastResult = "success";
    delete status.lastReason;
    delete status.lastError;
    pushRunHistory(status.history, { startedAt: now, trigger, result: "success", todaysReportReceived: data.todays_report_received });
  } catch (err: any) {
    status.lastRun = now;
    status.lastResult = "error";
    status.lastError = err.message;
    pushRunHistory(status.history, { startedAt: now, trigger, result: "error", error: err.message });
    console.warn(`[stockManagerEmailFetchScheduler] run failed (${trigger}, isolated, non-fatal):`, err.message);
  } finally {
    overlapGuard.exit();
  }
}

let started = false;

export function startStockManagerEmailFetchScheduler(): void {
  if (started) return;
  started = true;
  cron.schedule(MAIN_SCHEDULE, () => void runStockManagerEmailFetchJob("main"));
  cron.schedule(RETRY_SCHEDULE, () => void runStockManagerEmailFetchJob("retry"));

  // Real-world finding, 2026-11-11: node-cron's own tick loop missed
  // every slot from ~08:35 to ~12:40 IST that day (confirmed via its own
  // "missed execution" warnings), including both the 10:30 main run and
  // the 12:30 retry — so the report that had already arrived at 09:52
  // was never fetched at all. node-cron never catches up a missed tick
  // on its own; run_scheduled_fetch() is idempotent and safe to call
  // late, so a one-time startup catch-up (not a competing scheduler —
  // this still only ever calls the same runStockManagerEmailFetchJob())
  // closes that gap instead of silently waiting until tomorrow's tick.
  //
  // withConnectionRefusedBackoff wraps this because the FIRST live catch-
  // up attempt (restarting FastAPI + Express together to deploy this fix)
  // itself failed with "connect ECONNREFUSED 127.0.0.1:8000" — Express
  // started listening slightly before FastAPI had finished booting.
  if (shouldRunCatchUpNow(MAIN_SCHEDULE, new Date())) {
    console.log("[stockManagerEmailFetchScheduler] today's 10:30am slot already passed — running a one-time startup catch-up");
    void waitForFastApiHealthy().then(() => withConnectionRefusedBackoff(async () => {
      await runStockManagerEmailFetchJob("catchup");
      return { connectionRefused: status.lastError?.includes("ECONNREFUSED") ?? false };
    }));
  }

  console.log(
    "Stock manager email fetch scheduler started: 10:30 + 12:30 retry, Mon-Sat IST — read-only, " +
      "no-op until EMAIL_INGEST_ENABLED=true in .env"
  );
}

export function getStockManagerEmailFetchSchedulerStatus() {
  // Two real cron schedules (main + retry), unlike every other
  // *Scheduler.ts file's single `schedule` string — scheduler.routes.ts's
  // /status/all spreads this directly into one uniform-shaped job entry,
  // so both schedules are composited into that one field for display,
  // with the individual strings kept alongside for anything that wants
  // them precisely (e.g. this file's own tests).
  return { schedule: `${MAIN_SCHEDULE} (retry ${RETRY_SCHEDULE})`, mainSchedule: MAIN_SCHEDULE, retrySchedule: RETRY_SCHEDULE, status };
}

export async function runStockManagerEmailFetchJobNow(): Promise<void> {
  await runStockManagerEmailFetchJob("manual");
}

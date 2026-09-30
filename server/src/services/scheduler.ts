import cron from "node-cron";
import { pyClient } from "./pyClient";

// Replaces the old Windows Task Scheduler + .bat file approach (daily alert
// email, evening summary, auto PDF report) with in-process cron jobs. Times
// are fixed for now (24h format, server-local time) — could be made
// configurable via .env later if needed.
const SCHEDULE = {
  dailyAlertCheck: "0 9 * * *", // 9:00 AM daily
  eveningSummary: "0 18 * * *", // 6:00 PM daily
  autoStockReport: "0 8 * * 1", // 8:00 AM every Monday
};

interface JobStatus {
  lastRun: string | null;
  lastResult: "success" | "error" | "skipped" | null;
  lastError?: string;
}

const status: Record<string, JobStatus> = {
  dailyAlertCheck: { lastRun: null, lastResult: null },
  eveningSummary: { lastRun: null, lastResult: null },
  autoStockReport: { lastRun: null, lastResult: null },
};

function recipientList(): string[] {
  // Deliberately reads from the same .env keys the old app used
  // (REPORT_EMAIL_TO, falling back to ALERT_TO_EMAIL) rather than a new setting.
  const raw = process.env.REPORT_EMAIL_TO || process.env.ALERT_TO_EMAIL || "";
  return raw.split(",").map((e) => e.trim()).filter(Boolean);
}

// Phase 10.1 fix: these 3 legacy jobs each send a real external email and,
// unlike every Smart Feature added since, never checked the Kill Switch
// before doing so. Classified as EXTERNAL ACTION (real external send), not
// business execution — so this brings them under the Kill Switch (the
// correct minimal safety gate for a notification/reporting action) rather
// than the Approval Engine (scoped to business-execution actions; routing
// routine status emails through it would block a working, low-risk
// notification workflow with no matching benefit). See
// PHASE10_1_SECURITY_FIX_REPORT.md for the full per-job classification.
//
// The check itself fails OPEN (logs a warning, lets the job proceed) if the
// Kill Switch status call itself errors — a transiently unreachable
// FastAPI service must not silently and permanently disable every legacy
// report/alert email; the Kill Switch remains fully effective for any
// activation that the status call can actually observe.
async function isKillSwitchActive(): Promise<boolean> {
  try {
    const result = await pyClient.post<{ active: boolean }>("/agent-core/operations/kill-switch", { role: "md" });
    return Boolean(result?.active);
  } catch (err: any) {
    console.warn(`[scheduler] Kill switch status check failed, proceeding (fail-open): ${err.message}`);
    return false;
  }
}

async function runJob(name: string, fn: () => Promise<void>) {
  try {
    if (await isKillSwitchActive()) {
      status[name] = { lastRun: new Date().toISOString(), lastResult: "skipped", lastError: "Automation kill switch is active" };
      return;
    }
    await fn();
    status[name] = { lastRun: new Date().toISOString(), lastResult: "success" };
  } catch (err: any) {
    status[name] = { lastRun: new Date().toISOString(), lastResult: "error", lastError: err.message };
  }
}

async function dailyAlertCheck() {
  const alerts = await pyClient.get("/alerts");
  if (alerts.critical_count === 0 && alerts.high_count === 0) return;

  const emails = recipientList();
  if (emails.length === 0) return;

  const lines = [
    `Permaweld Daily Alert Check — ${new Date().toLocaleDateString("en-IN")}`,
    "",
    `Critical: ${alerts.critical_count} | High priority: ${alerts.high_count}`,
    "",
    ...Object.values(alerts.groups)
      .flat()
      .slice(0, 15)
      .map((a: any) => `[${a.priority}] ${a.message}`),
  ];

  await pyClient.post("/notifications/send-email", {
    to_emails: emails,
    subject: `Permaweld Alerts — ${alerts.critical_count} critical, ${alerts.high_count} high`,
    body_text: lines.join("\n"),
  });
}

async function eveningSummary() {
  const emails = recipientList();
  if (emails.length === 0) return;

  const { years } = await pyClient.get("/sales/years");
  const year = years[years.length - 1];
  const overview = await pyClient.get("/overview", { year });

  const lines = [
    `Permaweld Evening Summary — ${new Date().toLocaleDateString("en-IN")}`,
    "",
    `Total Revenue (${year}): Rs ${overview.total_revenue.toLocaleString("en-IN")}`,
    `Total Clients: ${overview.total_clients}`,
    `Total Outstanding: Rs ${overview.total_outstanding.toLocaleString("en-IN")}`,
    `Out of Stock: ${overview.out_of_stock} products`,
    `Pending Invoices: ${overview.pending_invoices}`,
  ];

  await pyClient.post("/notifications/send-email", {
    to_emails: emails,
    subject: `Permaweld Evening Summary — ${new Date().toLocaleDateString("en-IN")}`,
    body_text: lines.join("\n"),
  });
}

async function autoStockReport() {
  await pyClient.post("/notifications/send-stock-report", { send_email: true, send_whatsapp: false, category: "All" });
}

let started = false;

export function startScheduler() {
  if (started) return;
  started = true;

  cron.schedule(SCHEDULE.dailyAlertCheck, () => runJob("dailyAlertCheck", dailyAlertCheck));
  cron.schedule(SCHEDULE.eveningSummary, () => runJob("eveningSummary", eveningSummary));
  cron.schedule(SCHEDULE.autoStockReport, () => runJob("autoStockReport", autoStockReport));

  console.log("Scheduler started: daily alert check (9am), evening summary (6pm), auto stock report (Mon 8am)");
}

export function getSchedulerStatus() {
  return {
    schedule: SCHEDULE,
    status,
  };
}

const JOB_FNS: Record<string, () => Promise<void>> = { dailyAlertCheck, eveningSummary, autoStockReport };

export async function runJobNow(name: string): Promise<boolean> {
  const fn = JOB_FNS[name];
  if (!fn) return false;
  await runJob(name, fn);
  return true;
}

import cron from "node-cron";
import { pyClient } from "./pyClient";
import { isJobEnabled } from "./automationConfigClient";
import { OverlapGuard, pushRunHistory } from "./automationJobGuards";
import { getScheduleFor } from "../config/scheduleConfig";

// Phase 64 — the automation_config.py / scheduler.routes.ts "/status/all"
// job keys for these 3 jobs are prefixed "core." (they're flattened out
// of this file's single shared SCHEDULE/status record there) — reused
// verbatim here so a toggle in the Automation Center always matches the
// same key this file checks.
const JOB_KEYS: Record<string, string> = {
  dailyAlertCheck: "core.dailyAlertCheck",
  eveningSummary: "core.eveningSummary",
  autoStockReport: "core.autoStockReport",
};

// Replaces the old Windows Task Scheduler + .bat file approach (daily alert
// email, evening summary, auto PDF report) with in-process cron jobs.
// MASTER TASK v4, Phase 8: times now sourced from the centralized schedule
// config (same "core.*" keys scheduler.routes.ts already uses), defaults
// unchanged — 9:00 AM / 6:00 PM daily, 8:00 AM every Monday.
const SCHEDULE = {
  dailyAlertCheck: getScheduleFor(JOB_KEYS.dailyAlertCheck),
  eveningSummary: getScheduleFor(JOB_KEYS.eveningSummary),
  autoStockReport: getScheduleFor(JOB_KEYS.autoStockReport),
};

interface RunHistoryEntry {
  startedAt: string;
  result: "success" | "error" | "skipped";
  reason?: string;
  error?: string;
}

interface JobStatus {
  lastRun: string | null;
  lastResult: "success" | "error" | "skipped" | null;
  lastReason?: string;
  lastError?: string;
  history: RunHistoryEntry[];
}

const status: Record<string, JobStatus> = {
  dailyAlertCheck: { lastRun: null, lastResult: null, history: [] },
  eveningSummary: { lastRun: null, lastResult: null, history: [] },
  autoStockReport: { lastRun: null, lastResult: null, history: [] },
};

// Phase 64 — one overlap guard per job (not one shared across all 3): a
// slow dailyAlertCheck run must never block a concurrent, unrelated
// eveningSummary manual trigger, only a second overlapping run of the
// SAME job.
const overlapGuards: Record<string, OverlapGuard> = {
  dailyAlertCheck: new OverlapGuard(),
  eveningSummary: new OverlapGuard(),
  autoStockReport: new OverlapGuard(),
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
  const guard = overlapGuards[name];
  if (guard && !guard.tryEnter()) {
    console.warn(`[scheduler] ${name} skipped — a previous run is still in progress`);
    return;
  }
  const now = new Date().toISOString();
  const history = status[name]?.history ?? [];
  try {
    // Phase 64 — per-automation enable/disable, checked before the
    // pre-existing Kill Switch check below. Two distinct gates: this one
    // is "should this automation run at all" (an MD-operated on/off
    // switch for the job itself); the Kill Switch below is the existing,
    // broader "stop every automation's external effects right now" gate.
    // Both must allow it.
    if (!(await isJobEnabled(JOB_KEYS[name] ?? name))) {
      status[name] = { lastRun: now, lastResult: "skipped", lastReason: "disabled via Automation Center", history };
      pushRunHistory(history, { startedAt: now, result: "skipped", reason: "disabled via Automation Center" });
      return;
    }
    if (await isKillSwitchActive()) {
      status[name] = { lastRun: now, lastResult: "skipped", lastError: "Automation kill switch is active", history };
      pushRunHistory(history, { startedAt: now, result: "skipped", reason: "Automation kill switch is active" });
      return;
    }
    await fn();
    status[name] = { lastRun: now, lastResult: "success", history };
    pushRunHistory(history, { startedAt: now, result: "success" });
  } catch (err: any) {
    status[name] = { lastRun: now, lastResult: "error", lastError: err.message, history };
    pushRunHistory(history, { startedAt: now, result: "error", error: err.message });
  } finally {
    guard?.exit();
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

  // Owner request, 2026-11-20 — "show data-as-of next to each figure."
  // Reuses the EXISTING, already-cached /data-accuracy/report endpoint
  // (a plain file read, never a live Tally fan-out — see that route's
  // own comment) rather than adding a new one: it already carries both
  // the real Tally sync date (tally_data_as_of — covers Revenue/
  // Outstanding/Pending Invoices, all Tally-sourced) and the real
  // stock-manager report date (stock_manager_report_vs_tally.report_date
  // — covers Out of Stock). Never lets a freshness-lookup failure block
  // the real send — falls back to no as-of suffix, same philosophy
  // report_date_str's own "data as of" disclosure uses elsewhere.
  let tallyAsOf: string | null = null;
  let stockAsOf: string | null = null;
  try {
    const accuracy = await pyClient.get("/data-accuracy/report", { role: "md" });
    tallyAsOf = accuracy?.tally_data_as_of ?? null;
    stockAsOf = accuracy?.stock_manager_report_vs_tally?.report_date ?? null;
  } catch {
    // Freshness is a disclosure, never a precondition for sending — an
    // unreachable/erroring lookup here must never block the real send.
  }
  const tallySuffix = tallyAsOf ? ` (Tally data as of ${tallyAsOf})` : "";
  const stockSuffix = stockAsOf ? ` (stock report: ${stockAsOf})` : "";

  const lines = [
    `Permaweld Evening Summary — ${new Date().toLocaleDateString("en-IN")}`,
    "",
    `Total Revenue (${year}): Rs ${overview.total_revenue.toLocaleString("en-IN")}${tallySuffix}`,
    `Total Clients: ${overview.total_clients}`,
    `Total Outstanding: Rs ${overview.total_outstanding.toLocaleString("en-IN")}${tallySuffix}`,
    `Out of Stock: ${overview.out_of_stock} products${stockSuffix}`,
    `Pending Invoices: ${overview.pending_invoices}${tallySuffix}`,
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

  // Real-world finding, 2026-11-11: node-cron's own tick loop missed
  // every slot for hours that day, including this file's own 9am/6pm/Mon-
  // 8am runs — see automationJobGuards.ts's shouldRunCatchUpNow() for the
  // general fix this session applied to snapshot/tallyIngestion/
  // tenderDeadlineReminder/morningBriefing/stockManagerEmailFetch.
  // DELIBERATELY NOT applied to these 3: each of dailyAlertCheck(),
  // eveningSummary(), and autoStockReport() above calls POST
  // /notifications/send-email or /notifications/send-stock-report
  // directly, with NO day-level send-dedup anywhere in that path (unlike
  // every job this phase did add a catch-up to, each of which is
  // confirmed idempotent-by-day server-side). A catch-up here would be
  // safe the day a tick was truly missed outright — but UNSAFE the
  // moment it instead means "this already sent once today via its normal
  // tick, and the process simply restarted later the same day": that
  // restart would trigger a real DUPLICATE email to the MD/recipients.
  // Telling those two cases apart needs a persistent, day-level sent-flag
  // this endpoint doesn't have today — adding one is real, separate work,
  // not something to bundle into a catch-up fix given what's actually at
  // stake (a real external send, not a cache or an internal notification).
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

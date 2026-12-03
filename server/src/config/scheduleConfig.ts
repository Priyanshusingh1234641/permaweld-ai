import fs from "fs";
import path from "path";
import cron from "node-cron";

/**
 * MASTER TASK v4, Phase 8 — "Put all schedule times in one config...
 * Owner/MD can change later."
 *
 * ONE place every real scheduler's cron expression lives, by the exact
 * same job-key vocabulary `agent_core/operations/automation_config.py`'s
 * `KNOWN_JOB_KEYS` already uses for enable/disable — this is the
 * schedule-TIME half of that same per-job config, not a second,
 * competing key space.
 *
 * DEFAULT_SCHEDULES below are the REAL values every scheduler already
 * hardcoded before this phase (confirmed by reading each scheduler file)
 * — this phase centralizes them, it does not change any of them. The
 * task's own 5 named defaults (briefing 8:30, alerts 9:00, stock ingest
 * 10:30, daily report 19:00 Mon-Sat, weekly stock Mon 8:00) already
 * matched the real running values; the other ~8 keep their own real
 * pre-existing defaults.
 *
 * An override (data/automation_config/schedule_overrides.json, written
 * via POST /api/agent-core/operations/schedules/:jobKey, md-only) is
 * read synchronously at MODULE LOAD TIME — no new network dependency at
 * boot, and no change to how/when any scheduler calls cron.schedule().
 * Takes effect on the NEXT RESTART, not live — deliberately: tearing
 * down and re-registering a running node-cron job at runtime is a
 * materially different, riskier change than this phase asks for, and
 * every one of these schedulers is already independently verified live;
 * this stays a one-line, same-string-when-unconfigured change to each.
 *
 * Fails open to the real default on ANY read/parse/validation problem —
 * same philosophy automation_config.py's own is_enabled() already uses:
 * a config-read problem must never silently change when an automation
 * no one asked to change.
 */

const OVERRIDES_PATH = path.resolve(__dirname, "../../../data/automation_config/schedule_overrides.json");

export const DEFAULT_SCHEDULES: Record<string, string> = {
  "core.dailyAlertCheck": "0 9 * * *", // MASTER TASK v4 default: "alerts 9:00"
  "core.eveningSummary": "0 18 * * *",
  "core.autoStockReport": "0 8 * * 1", // MASTER TASK v4 default: "weekly stock Mon 8:00"
  snapshot: "0 7 * * *",
  // Owner request, 2026-11-26 — moved from 5:30 AM to 10:45 AM ("laptop
  // is reliably on by then"); kept 15 minutes after stockMasterSync's own
  // 10:30 AM slot (both share one Tally-connection lock — see
  // automationJobGuards.ts's retryUntilLockFree() for what happens if
  // stockMasterSync is still running when this fires).
  tallyIngestion: "45 10 * * *",
  // Owner request, 2026-11-25 — early morning, before the 7pm Daily
  // Business Report, so that report's stock-value/critical-stock-count
  // figures reflect a same-day refresh of stock_item_current. Owner
  // request, 2026-11-26 — moved from 6:00 AM to 10:30 AM, same "laptop
  // reliably on by then" reasoning as tallyIngestion above.
  stockMasterSync: "30 10 * * *",
  // Added 2026-12-04 (TASK BATCH item 1 follow-up) — run_master_sync()
  // (ledgers/groups/stock items/etc., including the ledger_master entity
  // type the non-customer-ledger exclusion rule depends on) was never on
  // any schedule — only stockMasterSync was, and that job never writes
  // to ledger_master. Between stockMasterSync's 10:30 slot and
  // tallyIngestion's 10:45 slot — all three share one Tally-connection
  // lock, see masterDataSyncScheduler.ts's own comment.
  masterDataSync: "35 10 * * *",
  alertObservation: "0 * * * *",
  quotationFollowup: "0 * * * *",
  collectionFollowup: "15 * * * *",
  morningBriefing: "30 8 * * *", // MASTER TASK v4 default: "briefing 8:30"
  businessReportDigest: "0 19 * * 1-6", // MASTER TASK v4 default: "daily report 19:00 Mon-Sat"
  stockManagerEmailFetch: "30 10 * * 1-6", // MASTER TASK v4 default: "stock ingest 10:30"
  stockManagerEmailFetchRetry: "30 12 * * 1-6",
  tenderDeadlineReminder: "15 9 * * *",
  // dataIngestion already has its own, pre-existing env-var override
  // (DATA_INGESTION_REFRESH_CRON, dataIngestionScheduler.ts's own
  // resolveSchedule()) — registered here for the viewer only, never
  // re-routed through this module's own override file, so there is
  // exactly one real mechanism controlling it, not two.
  dataIngestion: "*/15 * * * *",
  // "dailyReport" (dailyReportScheduler.ts) is deliberately NOT listed
  // here: its send time is already MD-configurable at runtime through
  // its own, separate mechanism (a persisted send_time + a 5-minute
  // internal tick that checks "has that time arrived yet", not a single
  // fixed cron expression) — adding a second, competing schedule concept
  // for the same job would contradict, not centralize, that existing
  // control.
};

interface OverridesFile {
  overrides: Record<string, string>;
}

function readOverridesFile(): OverridesFile {
  try {
    const raw = fs.readFileSync(OVERRIDES_PATH, "utf-8");
    const parsed = JSON.parse(raw);
    if (parsed && typeof parsed === "object" && typeof parsed.overrides === "object") {
      return parsed as OverridesFile;
    }
    return { overrides: {} };
  } catch {
    return { overrides: {} }; // missing file, bad JSON, anything — fail open to defaults
  }
}

/** Synchronous, safe to call at module load time in any scheduler file. */
export function getScheduleFor(jobKey: string): string {
  const fallback = DEFAULT_SCHEDULES[jobKey];
  if (fallback === undefined) {
    throw new Error(`getScheduleFor: "${jobKey}" is not a known job key — add it to DEFAULT_SCHEDULES first`);
  }
  const overrides = readOverridesFile();
  const override = overrides.overrides[jobKey];
  if (override && cron.validate(override)) return override;
  return fallback;
}

export function listSchedules(): { jobKey: string; defaultCron: string; overrideCron: string | null; effectiveCron: string }[] {
  const overrides = readOverridesFile();
  return Object.keys(DEFAULT_SCHEDULES).map((jobKey) => {
    const overrideCron = overrides.overrides[jobKey] && cron.validate(overrides.overrides[jobKey]) ? overrides.overrides[jobKey] : null;
    return { jobKey, defaultCron: DEFAULT_SCHEDULES[jobKey], overrideCron, effectiveCron: overrideCron ?? DEFAULT_SCHEDULES[jobKey] };
  });
}

export function setScheduleOverride(jobKey: string, cronExpression: string): void {
  if (DEFAULT_SCHEDULES[jobKey] === undefined) {
    throw new Error(`${jobKey} is not a known job key`);
  }
  if (!cron.validate(cronExpression)) {
    throw new Error(`${cronExpression} is not a valid cron expression`);
  }
  const current = readOverridesFile();
  current.overrides[jobKey] = cronExpression;
  fs.mkdirSync(path.dirname(OVERRIDES_PATH), { recursive: true });
  fs.writeFileSync(OVERRIDES_PATH, JSON.stringify(current, null, 2), "utf-8");
}

export function clearScheduleOverride(jobKey: string): void {
  const current = readOverridesFile();
  delete current.overrides[jobKey];
  fs.mkdirSync(path.dirname(OVERRIDES_PATH), { recursive: true });
  fs.writeFileSync(OVERRIDES_PATH, JSON.stringify(current, null, 2), "utf-8");
}

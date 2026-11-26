import cron from "node-cron";
import { pyClient } from "./pyClient";
import { isJobEnabled } from "./automationConfigClient";
import {
  LockStartResponse,
  OverlapGuard,
  PollableJobStatus,
  pollUntilJobFinishes,
  pushRunHistory,
  retryUntilLockFree,
  shouldRunCatchUpNow,
  waitForFastApiHealthy,
  withConnectionRefusedBackoff,
} from "./automationJobGuards";
import { getScheduleFor } from "../config/scheduleConfig";

const JOB_KEY = "stockMasterSync";

/**
 * Stock/ledger master-data sync scheduler — owner request, 2026-11-25.
 *
 * agent_core.tally_history.master_sync.run_stock_and_outstanding_sync()
 * (stock_item_current's real per-item quantity/value + the ledger-level
 * outstanding substitute) was NEVER called by any scheduler before this
 * — confirmed by search, the only existing callers were a test and a
 * one-off manual script run during the 2026-11-25 investigation, which
 * is exactly why the stock snapshot was stuck 16 days stale (last
 * refreshed 2026-11-09) while nothing in the automated pipeline ever
 * refreshed it again.
 *
 * Runs once daily, early morning (default 6:00am — before the 7pm Daily
 * Business Report, so the report's own stock-value/critical-stock-count
 * figures reflect a same-day refresh) and uses the EXACT SAME
 * background-job + cross-process-lock pattern tallyIngestionScheduler.ts
 * now uses (agent_core.tally_history.sync_run_status): a full master
 * sync takes real seconds-to-minutes depending on Tally's own response
 * time, and — critically — the lock is SHARED with Tally ingestion, so
 * this can never run at the same time as a voucher ingestion pass (both
 * talk to the same Tally connection and the same historical store).
 *
 * override_existing=True on the Python side — this sync's whole point
 * is refreshing an otherwise-stale snapshot with the live company's
 * CURRENT data, never append-only accumulation of now-outdated rows.
 *
 * PID lock: reuses the existing single process-wide scheduler lock in
 * schedulerLock.ts, same as every other scheduler — index.ts starts
 * this only inside the same `if (acquireSchedulerLock())` block.
 */
const SCHEDULE = getScheduleFor(JOB_KEY); // default: 10:30 AM IST daily (owner request, 2026-11-26) — before tallyIngestion's own 10:45 AM slot, both well before the 7pm Daily Business Report

type StockMasterSyncResult = "success" | "error" | "skipped";

interface RunHistoryEntry {
  startedAt: string;
  result: StockMasterSyncResult;
  recordsAdded?: number;
  error?: string;
}

interface StockMasterSyncStatus {
  lastRun: string | null;
  lastSuccess: string | null;
  lastFailure: string | null;
  lastResult: StockMasterSyncResult | null;
  lastReason?: string;
  lastError?: string;
  recordsFetched?: number;
  recordsAdded?: number;
  duplicatesSkipped?: number;
  history: RunHistoryEntry[];
}

const status: StockMasterSyncStatus = {
  lastRun: null,
  lastSuccess: null,
  lastFailure: null,
  lastResult: null,
  history: [],
};
const overlapGuard = new OverlapGuard();

interface MasterSyncResponse {
  status: "OK" | "TALLY_UNAVAILABLE" | "COMPANY_MISMATCH";
  records_fetched: number;
  records_added: number;
  duplicates_skipped: number;
  errors: string[];
  configured_company?: string | null;
  actual_company?: string | null;
}

interface SyncRunStatusResponse extends PollableJobStatus {
  started_at?: string | null;
  completed_at?: string | null;
  duration_seconds?: number | null;
  result?: MasterSyncResponse | null;
  error?: string | null;
}

async function runStockMasterSyncJob(): Promise<void> {
  if (!overlapGuard.tryEnter()) {
    console.warn("[stockMasterSyncScheduler] skipped — a previous run is still running");
    return;
  }
  const now = new Date().toISOString();
  status.lastRun = now;
  try {
    if (!(await isJobEnabled(JOB_KEY))) {
      status.lastResult = "skipped";
      status.lastReason = "disabled";
      delete status.lastError;
      pushRunHistory(status.history, { startedAt: now, result: "skipped" });
      return;
    }
    delete status.lastReason;

    // Fix, 2026-11-26 — this lock is SHARED with tallyIngestion. A
    // single immediate "already_running" skip used to drop this run
    // entirely for the day; retryUntilLockFree() queues instead, re-
    // attempting every 60s for up to 30 minutes before giving up.
    const { response: startResp, gaveUp } = await retryUntilLockFree(() =>
      pyClient.post<LockStartResponse>("/tally-connect/stock-master-sync/background", {})
    );
    if (gaveUp) {
      status.lastResult = "skipped";
      status.lastReason = `gave up after 30 minutes waiting for the shared Tally lock — still held by ${startResp?.running_job_type ?? "another sync"} (started ${startResp?.started_at ?? "unknown time"})`;
      pushRunHistory(status.history, { startedAt: now, result: "skipped", error: status.lastReason });
      console.warn(`[stockMasterSyncScheduler] ${status.lastReason}`);
      return;
    }

    const { timedOut, finalStatus } = await pollUntilJobFinishes<SyncRunStatusResponse>(
      () => pyClient.get<Record<string, SyncRunStatusResponse>>("/tally-connect/sync-status").then((all) => all?.["stock_master_sync"])
    );
    if (timedOut) {
      status.lastResult = "error";
      status.lastFailure = now;
      status.lastError = "Stock master sync did not finish within the polling budget — it may still be running; check /tally-connect/sync-status.";
      pushRunHistory(status.history, { startedAt: now, result: "error", error: status.lastError });
      return;
    }
    if (finalStatus?.status === "error") {
      status.lastResult = "error";
      status.lastFailure = now;
      status.lastError = finalStatus.error ?? "Stock master sync failed";
      pushRunHistory(status.history, { startedAt: now, result: "error", error: status.lastError });
      return;
    }

    const data = finalStatus?.result ?? undefined;
    status.recordsFetched = data?.records_fetched ?? 0;
    status.recordsAdded = data?.records_added ?? 0;
    status.duplicatesSkipped = data?.duplicates_skipped ?? 0;

    if (data?.status === "OK") {
      status.lastResult = "success";
      status.lastSuccess = now;
      delete status.lastError;
      pushRunHistory(status.history, { startedAt: now, result: "success", recordsAdded: status.recordsAdded });
    } else if (data?.status === "TALLY_UNAVAILABLE") {
      status.lastResult = "error";
      status.lastFailure = now;
      status.lastError = data?.errors?.[0] ?? "Tally unavailable";
      pushRunHistory(status.history, { startedAt: now, result: "error", error: status.lastError });
    } else if (data?.status === "COMPANY_MISMATCH") {
      status.lastResult = "error";
      status.lastFailure = now;
      status.lastError = data?.errors?.[0] ?? "Tally: wrong company open";
      pushRunHistory(status.history, { startedAt: now, result: "error", error: status.lastError });
    } else {
      status.lastResult = "error";
      status.lastFailure = now;
      status.lastError = data?.errors?.join("; ");
      pushRunHistory(status.history, { startedAt: now, result: "error", error: status.lastError });
    }
  } catch (err: any) {
    status.lastResult = "error";
    status.lastFailure = now;
    status.lastError = err.message;
    pushRunHistory(status.history, { startedAt: now, result: "error", error: err.message });
    console.warn("[stockMasterSyncScheduler] run failed (isolated, non-fatal to other jobs):", err.message);
  } finally {
    overlapGuard.exit();
  }
}

let started = false;

export function startStockMasterSyncScheduler(): void {
  if (started) return;
  started = true;
  cron.schedule(SCHEDULE, () => void runStockMasterSyncJob());

  console.log(`Stock master sync scheduler started: ${SCHEDULE} — isolated from other schedulers`);
}

// Same startup-catch-up reasoning as tallyIngestionScheduler.ts's own
// (node-cron never catches up a missed tick on its own) — this job is
// idempotent-by-day server-side (override_existing=True simply
// re-refreshes the same snapshot), so a late or repeated call is always
// safe.
//
// Fix, 2026-11-26 — deliberately NOT fired from inside
// startStockMasterSyncScheduler() anymore (it used to be, racing against
// tallyIngestionScheduler.ts's own independent catch-up, since both
// share one Tally-connection lock). This is now a separate, awaitable
// function index.ts calls FIRST (before tallyIngestion's own catch-up),
// so the two never race on startup — see index.ts's own comment at that
// call site.
export async function catchUpStockMasterSyncIfNeeded(): Promise<void> {
  if (!shouldRunCatchUpNow(SCHEDULE, new Date())) return;
  console.log("[stockMasterSyncScheduler] today's scheduled slot already passed — running a one-time startup catch-up");
  await waitForFastApiHealthy();
  await withConnectionRefusedBackoff(async () => {
    await runStockMasterSyncJob();
    return { connectionRefused: status.lastError?.includes("ECONNREFUSED") ?? false };
  });
}

export function getStockMasterSyncSchedulerStatus() {
  return { schedule: SCHEDULE, status };
}

export async function runStockMasterSyncJobNow(): Promise<void> {
  await runStockMasterSyncJob();
}

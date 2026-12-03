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

const JOB_KEY = "masterDataSync";

/**
 * Master-data (ledgers/groups/voucher types/stock item masters/etc.)
 * sync scheduler — added 2026-12-04 (TASK BATCH item 1 follow-up).
 *
 * agent_core.tally_history.master_sync.run_master_sync() was never called
 * by any scheduler at all — confirmed by search, the only existing
 * callers were a test and one-off manual runs. stockMasterSyncScheduler.ts
 * (above/alongside this file) looks like it covers "master sync" but it
 * actually calls run_stock_and_outstanding_sync(), which only refreshes
 * stock_item_current and ledger_outstanding — it never writes to the
 * ledger_master entity type. That's the real reason ledger_master sat
 * stale since 2026-10-15 (confirmed: every record in it was still
 * stamped with the PREVIOUS fiscal year's company name) despite
 * stockMasterSync running daily the whole time — the non-customer-ledger
 * exclusion rule (agent_core/tally_history/non_customer_ledgers.py) reads
 * ledger_master's `parent` (Tally group) field, so a stale/missing entry
 * there is exactly how "Permaweld Mumbai A/c" stayed misclassified as a
 * customer for so long.
 *
 * Runs once daily, between stockMasterSync's own 10:30 AM slot and
 * tallyIngestion's 10:45 AM slot — all three share ONE Tally-connection
 * lock (agent_core.tally_history.sync_run_status), so this is sequenced,
 * never parallel, with the other two; retryUntilLockFree() queues (rather
 * than dropping) a run if either neighbor is still mid-run when this
 * fires. override_existing=True on the Python side — this sync's whole
 * point is refreshing an otherwise-stale snapshot with the live
 * company's CURRENT data, never append-only accumulation of now-outdated
 * rows (same choice stockMasterSync already makes).
 *
 * PID lock: reuses the existing single process-wide scheduler lock in
 * schedulerLock.ts, same as every other scheduler — index.ts starts this
 * only inside the same `if (acquireSchedulerLock())` block.
 */
const SCHEDULE = getScheduleFor(JOB_KEY); // default: 10:35 AM IST daily — between stockMasterSync (10:30) and tallyIngestion (10:45)

type MasterDataSyncResult = "success" | "error" | "skipped";

interface RunHistoryEntry {
  startedAt: string;
  result: MasterDataSyncResult;
  recordsAdded?: number;
  error?: string;
}

interface MasterDataSyncStatus {
  lastRun: string | null;
  lastSuccess: string | null;
  lastFailure: string | null;
  lastResult: MasterDataSyncResult | null;
  lastReason?: string;
  lastError?: string;
  recordsFetched?: number;
  recordsAdded?: number;
  duplicatesSkipped?: number;
  history: RunHistoryEntry[];
}

const status: MasterDataSyncStatus = {
  lastRun: null,
  lastSuccess: null,
  lastFailure: null,
  lastResult: null,
  history: [],
};
const overlapGuard = new OverlapGuard();

interface MasterSyncResponse {
  status: "OK" | "PARTIAL_ERROR" | "TALLY_UNAVAILABLE" | "COMPANY_MISMATCH";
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

async function runMasterDataSyncJob(): Promise<void> {
  if (!overlapGuard.tryEnter()) {
    console.warn("[masterDataSyncScheduler] skipped — a previous run is still running");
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

    // Same reasoning as stockMasterSyncScheduler.ts's own comment — this
    // lock is SHARED with tallyIngestion AND stockMasterSync. A single
    // immediate "already_running" skip would drop this run entirely for
    // the day; retryUntilLockFree() queues instead, re-attempting every
    // 60s for up to 30 minutes before giving up.
    const { response: startResp, gaveUp } = await retryUntilLockFree(() =>
      pyClient.post<LockStartResponse>("/tally-connect/master-data-sync/background", {})
    );
    if (gaveUp) {
      status.lastResult = "skipped";
      status.lastReason = `gave up after 30 minutes waiting for the shared Tally lock — still held by ${startResp?.running_job_type ?? "another sync"} (started ${startResp?.started_at ?? "unknown time"})`;
      pushRunHistory(status.history, { startedAt: now, result: "skipped", error: status.lastReason });
      console.warn(`[masterDataSyncScheduler] ${status.lastReason}`);
      return;
    }

    const { timedOut, finalStatus } = await pollUntilJobFinishes<SyncRunStatusResponse>(
      () => pyClient.get<Record<string, SyncRunStatusResponse>>("/tally-connect/sync-status").then((all) => all?.["master_data_sync"])
    );
    if (timedOut) {
      status.lastResult = "error";
      status.lastFailure = now;
      status.lastError = "Master data sync did not finish within the polling budget — it may still be running; check /tally-connect/sync-status.";
      pushRunHistory(status.history, { startedAt: now, result: "error", error: status.lastError });
      return;
    }
    if (finalStatus?.status === "error") {
      status.lastResult = "error";
      status.lastFailure = now;
      status.lastError = finalStatus.error ?? "Master data sync failed";
      pushRunHistory(status.history, { startedAt: now, result: "error", error: status.lastError });
      return;
    }

    const data = finalStatus?.result ?? undefined;
    status.recordsFetched = data?.records_fetched ?? 0;
    status.recordsAdded = data?.records_added ?? 0;
    status.duplicatesSkipped = data?.duplicates_skipped ?? 0;

    if (data?.status === "OK" || data?.status === "PARTIAL_ERROR") {
      status.lastResult = data.status === "OK" ? "success" : "error";
      if (data.status === "OK") {
        status.lastSuccess = now;
        delete status.lastError;
      } else {
        status.lastFailure = now;
        status.lastError = data?.errors?.join("; ");
      }
      pushRunHistory(status.history, { startedAt: now, result: status.lastResult, recordsAdded: status.recordsAdded, error: status.lastError });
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
    console.warn("[masterDataSyncScheduler] run failed (isolated, non-fatal to other jobs):", err.message);
  } finally {
    overlapGuard.exit();
  }
}

let started = false;

export function startMasterDataSyncScheduler(): void {
  if (started) return;
  started = true;
  cron.schedule(SCHEDULE, () => void runMasterDataSyncJob());

  console.log(`Master data sync scheduler started: ${SCHEDULE} — isolated from other schedulers`);
}

// Same startup-catch-up reasoning as stockMasterSyncScheduler.ts's own —
// deliberately NOT fired from inside startMasterDataSyncScheduler()
// (it would race against the other two shared-lock schedulers' own
// independent catch-ups). index.ts sequences all three explicitly:
// stockMasterSync's catch-up, then this one, then tallyIngestion's.
export async function catchUpMasterDataSyncIfNeeded(): Promise<void> {
  if (!shouldRunCatchUpNow(SCHEDULE, new Date())) return;
  console.log("[masterDataSyncScheduler] today's scheduled slot already passed — running a one-time startup catch-up");
  await waitForFastApiHealthy();
  await withConnectionRefusedBackoff(async () => {
    await runMasterDataSyncJob();
    return { connectionRefused: status.lastError?.includes("ECONNREFUSED") ?? false };
  });
}

export function getMasterDataSyncSchedulerStatus() {
  return { schedule: SCHEDULE, status };
}

export async function runMasterDataSyncJobNow(): Promise<void> {
  await runMasterDataSyncJob();
}

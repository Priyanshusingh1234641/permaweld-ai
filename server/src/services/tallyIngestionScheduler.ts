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

const JOB_KEY = "tallyIngestion";

/**
 * Isolated Tally Historical Ingestion scheduler — Phase 27.
 *
 * A SEPARATE file from services/scheduler.ts and services/snapshotScheduler.ts,
 * with its own cron registration and its own start function, following the
 * exact isolation pattern snapshotScheduler.ts already established: it
 * imports nothing from either of those files, and neither imports from this
 * one. Shares only `cron` and `pyClient` — the same libraries every
 * scheduled job in this codebase already uses.
 *
 * Kill Switch: deliberately NOT routed through agent_core's kill switch,
 * for the same reason snapshotScheduler.ts's daily snapshot capture is not
 * (see that file's own comment) — the Kill Switch exists to gate risky
 * ACTIONS (external messages, business-record writes, payments). This job
 * takes none of those: it only performs a local, read-only HTTP fetch from
 * Tally and appends to its own new, isolated
 * data/tally_history/tally_historical_store.json file — it never touches
 * any existing authoritative business file. This is the same risk class as
 * the daily snapshot job, which is likewise excluded from Kill Switch
 * gating.
 *
 * PID lock: reuses the existing single process-wide scheduler lock in
 * schedulerLock.ts — this file adds no lock of its own; index.ts starts it
 * only inside the same `if (acquireSchedulerLock())` block as the other
 * schedulers.
 *
 * Failure isolation: a Tally ingestion failure is recorded in this file's
 * own status only. It can never mark the (unrelated) daily-alert, evening-
 * summary, auto-stock-report, snapshot, or learning-capture jobs as
 * successful or failed — those live in different files with their own
 * status objects, and this file calls none of them.
 */
const SCHEDULE = getScheduleFor(JOB_KEY); // default: 10:45 AM IST daily (owner request, 2026-11-26) — after stockMasterSync's own 10:30 AM slot

type TallyIngestionResult = "success" | "partial_error" | "unavailable" | "error" | "skipped" | "company_mismatch";

interface RunHistoryEntry {
  startedAt: string;
  result: TallyIngestionResult;
  recordsAdded?: number;
  error?: string;
}

// MASTER TASK v3, Part 2 — the analytics-store rebuild's own status,
// tracked the SAME way this file already tracks the Tally ingestion
// itself (lastRun/lastSuccess/lastFailure/lastError) — the existing,
// established pattern for making a scheduled job's failures visible in
// this codebase, reused rather than inventing a new one.
interface AnalyticsStoreRebuildStatus {
  lastRun: string | null;
  lastSuccess: string | null;
  lastFailure: string | null;
  lastResult: "success" | "partial_error" | "error" | "skipped" | null;
  lastError?: string;
}

// MASTER TASK v3, Part 4 — Smart Stock Calculator's alert check, same
// visibility pattern as analyticsStoreRebuild above. Piggybacks on this
// EXISTING job (runs right after a successful analytics-store rebuild, so
// it always reads the day's freshest data) rather than a new scheduler
// file, per Global Rule 15. TEST MODE only — see stock_alert_notifier.py.
interface StockAlertCheckStatus {
  lastRun: string | null;
  lastSuccess: string | null;
  lastFailure: string | null;
  lastResult: "success" | "error" | null;
  lastError?: string;
  queuedCount?: number;
}

interface TallyIngestionStatus {
  lastRun: string | null;
  lastSuccess: string | null;
  lastFailure: string | null;
  lastResult: TallyIngestionResult | null;
  lastReason?: string;
  lastError?: string;
  recordsFetched?: number;
  recordsAdded?: number;
  duplicatesSkipped?: number;
  history: RunHistoryEntry[];
  analyticsStoreRebuild: AnalyticsStoreRebuildStatus;
  stockAlertCheck: StockAlertCheckStatus;
  // MASTER TASK v3 — company-targeting fix. Populated only on a
  // "company_mismatch" result, so "Tally: wrong company open" is visible
  // on this same sync status object, not only on the /data-accuracy page.
  configuredCompany?: string | null;
  actualCompany?: string | null;
}

const status: TallyIngestionStatus = {
  lastRun: null,
  lastSuccess: null,
  lastFailure: null,
  lastResult: null,
  history: [],
  analyticsStoreRebuild: { lastRun: null, lastSuccess: null, lastFailure: null, lastResult: null },
  stockAlertCheck: { lastRun: null, lastSuccess: null, lastFailure: null, lastResult: null },
};
const overlapGuard = new OverlapGuard();

interface IngestionResponse {
  status: "OK" | "PARTIAL_ERROR" | "TALLY_UNAVAILABLE" | "COMPANY_MISMATCH";
  records_fetched: number;
  records_added: number;
  duplicates_skipped: number;
  errors: string[];
  // MASTER TASK v3 — company-targeting fix. Present only when status is
  // COMPANY_MISMATCH.
  configured_company?: string | null;
  actual_company?: string | null;
  // MASTER TASK v3, Part 2 — present when the request omits an explicit
  // from_date (the daily schedule's own real call): /ingest-historical
  // now runs BOTH the summary-level ingestion and the previously-
  // unwired line-item detail ingestion (sales_detail included, for the
  // first time ever on an ongoing basis) in one request and returns
  // both sub-results alongside the combined totals above. Optional
  // because an explicit-from_date caller still gets the older,
  // summary+detail-but-not-nested shape (see the FastAPI router).
  summary?: unknown;
  detail?: unknown;
}

// Owner request, 2026-11-25 — matches agent_core.tally_history.
// sync_run_status.JobRunStatus's own to_dict() shape exactly (the
// Python side is the one source of truth for this record; this is just
// its TS mirror for the one field this scheduler reads).
interface SyncRunStatusResponse extends PollableJobStatus {
  started_at?: string | null;
  completed_at?: string | null;
  duration_seconds?: number | null;
  result?: IngestionResponse | null;
  error?: string | null;
}

// MASTER TASK v3, Part 2 — this job now does meaningfully more real work
// per run (summary + previously-unwired detail ingestion together) than
// the shared 60s pyClient default was sized for, even with the
// incremental-window fix keeping each individual Tally fetch small. A
// generous but still bounded ceiling — if a single run genuinely needs
// longer than this, that itself is worth surfacing as a real failure
// rather than silently waiting indefinitely.
const INGESTION_TIMEOUT_MS = 180_000;

// MASTER TASK v3, Part 2 — rebuilds the DuckDB analytics store (agent_
// core/analytics_store/) right after a Tally sync, so the Data Accuracy
// Agent (and the /data-accuracy page) are never comparing against a
// stale projection. Piggybacks on this EXISTING scheduled job rather than
// a new scheduler file, per Global Rule 15 ("every scheduled job uses
// EXISTING scheduler") — the analytics store only needs rebuilding when
// the data it's built from (Tally's historical store) actually changed,
// which is exactly when this job runs. Retries once on failure; a second
// failure is recorded in this job's own status (analyticsStoreRebuild),
// visible via getTallyIngestionSchedulerStatus() the same way the Tally
// ingestion's own failures already are — this codebase's existing
// standard for scheduled-job failure visibility (no scheduler file today
// feeds a separate in-app alert queue for its own failures either).
interface RebuildResponse {
  status: "OK" | "PARTIAL_ERROR";
  errors: string[];
}

async function rebuildAnalyticsStoreWithRetry(): Promise<void> {
  const now = new Date().toISOString();
  status.analyticsStoreRebuild.lastRun = now;
  for (let attempt = 1; attempt <= 2; attempt++) {
    try {
      const data = await pyClient.post<RebuildResponse>("/data-accuracy/rebuild?role=md", {}, INGESTION_TIMEOUT_MS);
      status.analyticsStoreRebuild.lastResult = data?.status === "OK" ? "success" : "partial_error";
      status.analyticsStoreRebuild.lastSuccess = now;
      delete status.analyticsStoreRebuild.lastError;
      if (data?.status !== "OK") {
        status.analyticsStoreRebuild.lastError = data?.errors?.join("; ");
      }
      return;
    } catch (err: any) {
      if (attempt === 2) {
        status.analyticsStoreRebuild.lastResult = "error";
        status.analyticsStoreRebuild.lastFailure = now;
        status.analyticsStoreRebuild.lastError = err.message;
        console.warn("[tallyIngestionScheduler] analytics store rebuild failed after retry (isolated, non-fatal):", err.message);
      }
    }
  }
}

interface StockAlertCheckResponse {
  status: "OK" | "DATA_NOT_AVAILABLE";
  queued?: unknown[];
}

async function runStockAlertCheck(): Promise<void> {
  const now = new Date().toISOString();
  status.stockAlertCheck.lastRun = now;
  try {
    const data = await pyClient.post<StockAlertCheckResponse>("/smart-stock/check-alerts?role=md", {}, INGESTION_TIMEOUT_MS);
    status.stockAlertCheck.lastResult = "success";
    status.stockAlertCheck.lastSuccess = now;
    status.stockAlertCheck.queuedCount = data?.queued?.length ?? 0;
    delete status.stockAlertCheck.lastError;
  } catch (err: any) {
    status.stockAlertCheck.lastResult = "error";
    status.stockAlertCheck.lastFailure = now;
    status.stockAlertCheck.lastError = err.message;
    console.warn("[tallyIngestionScheduler] stock alert check failed (isolated, non-fatal):", err.message);
  }
}

async function runTallyIngestionJob(): Promise<void> {
  if (!overlapGuard.tryEnter()) {
    console.warn("[tallyIngestionScheduler] skipped — a previous ingestion run is still running");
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

    // Owner request, 2026-11-25 — start the real ingestion (behind
    // agent_core.tally_history.sync_run_status's cross-process lock)
    // and poll its status instead of one blocking call under a fixed
    // timeout. See pollUntilJobFinishes's own comment (automationJob
    // Guards.ts) for why a background-job pattern was chosen over just
    // raising the timeout.
    //
    // Fix, 2026-11-26 — this lock is SHARED with stockMasterSync. A
    // single immediate "already_running" skip used to drop this run
    // entirely for the day; retryUntilLockFree() queues instead, re-
    // attempting every 60s for up to 30 minutes before giving up.
    const { response: startResp, gaveUp } = await retryUntilLockFree(() =>
      pyClient.post<LockStartResponse>("/tally-connect/ingest-historical/background", {})
    );
    if (gaveUp) {
      status.lastResult = "skipped";
      status.lastReason = `gave up after 30 minutes waiting for the shared Tally lock — still held by ${startResp?.running_job_type ?? "another sync"} (started ${startResp?.started_at ?? "unknown time"})`;
      pushRunHistory(status.history, { startedAt: now, result: "skipped", error: status.lastReason });
      console.warn(`[tallyIngestionScheduler] ${status.lastReason}`);
      return;
    }

    const { timedOut, finalStatus } = await pollUntilJobFinishes<SyncRunStatusResponse>(
      () => pyClient.get<Record<string, SyncRunStatusResponse>>("/tally-connect/sync-status").then((all) => all?.["tally_ingestion"])
    );
    if (timedOut) {
      status.lastResult = "error";
      status.lastFailure = now;
      status.lastError = "Tally ingestion did not finish within the polling budget — it may still be running; check /tally-connect/sync-status.";
      pushRunHistory(status.history, { startedAt: now, result: "error", error: status.lastError });
      return;
    }
    if (finalStatus?.status === "error") {
      status.lastResult = "error";
      status.lastFailure = now;
      status.lastError = finalStatus.error ?? "Tally ingestion failed";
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
      await rebuildAnalyticsStoreWithRetry();
      await runStockAlertCheck();
    } else if (data?.status === "TALLY_UNAVAILABLE") {
      status.lastResult = "unavailable";
      status.lastError = data?.errors?.[0];
      pushRunHistory(status.history, { startedAt: now, result: "unavailable", error: status.lastError });
    } else if (data?.status === "COMPANY_MISMATCH") {
      // MASTER TASK v3 — company-targeting fix. No rebuild on this
      // branch — nothing was ingested, so rebuilding the analytics store
      // would be pointless (and, if ever changed to run anyway, could
      // look like a fresh success when the actual sync aborted writing
      // anything). See MASTER_V3_PROGRESS.md's "CRITICAL CORRECTION".
      status.lastResult = "company_mismatch";
      status.lastFailure = now;
      status.configuredCompany = data?.configured_company ?? null;
      status.actualCompany = data?.actual_company ?? null;
      status.lastError = data?.errors?.[0] ?? "Tally: wrong company open";
      pushRunHistory(status.history, { startedAt: now, result: "company_mismatch", error: status.lastError });
    } else {
      status.lastResult = "partial_error";
      status.lastError = data?.errors?.join("; ");
      pushRunHistory(status.history, { startedAt: now, result: "partial_error", recordsAdded: status.recordsAdded, error: status.lastError });
      await rebuildAnalyticsStoreWithRetry();
      await runStockAlertCheck();
    }
  } catch (err: any) {
    status.lastResult = "error";
    status.lastFailure = now;
    status.lastError = err.message;
    pushRunHistory(status.history, { startedAt: now, result: "error", error: err.message });
    console.warn("[tallyIngestionScheduler] ingestion run failed (isolated, non-fatal to other jobs):", err.message);
  } finally {
    overlapGuard.exit();
  }
}

let started = false;

export function startTallyIngestionScheduler(): void {
  if (started) return;
  started = true;
  cron.schedule(SCHEDULE, () => void runTallyIngestionJob());

  console.log("Tally ingestion scheduler started: historical sync (10:45am) — isolated from other schedulers");
}

// Real-world finding, 2026-11-11: node-cron's own tick loop missed every
// slot for hours that day (confirmed via its own "missed execution"
// warnings), and node-cron never catches up a missed tick on its own. The
// real ingestion is dedup/append-only by design (agent_core/tally_history/
// ingestion.py's own guarantee), so a late or repeated call is always
// safe — a one-time startup catch-up closes the gap instead of silently
// waiting until tomorrow.
//
// Fix, 2026-11-26 — deliberately NOT fired from inside
// startTallyIngestionScheduler() anymore (it used to be, racing against
// stockMasterSyncScheduler.ts's own independent catch-up, since both
// share one Tally-connection lock). This is now a separate, awaitable
// function index.ts calls explicitly AFTER stockMasterSync's own catch-up
// has fully finished, so the two never race on startup — see index.ts's
// own comment at that call site.
export async function catchUpTallyIngestionIfNeeded(): Promise<void> {
  if (!shouldRunCatchUpNow(SCHEDULE, new Date())) return;
  console.log("[tallyIngestionScheduler] today's 10:45am slot already passed — running a one-time startup catch-up");
  await waitForFastApiHealthy();
  await withConnectionRefusedBackoff(async () => {
    await runTallyIngestionJob();
    return { connectionRefused: status.lastError?.includes("ECONNREFUSED") ?? false };
  });
}

export function getTallyIngestionSchedulerStatus() {
  return { schedule: SCHEDULE, status };
}

export async function runTallyIngestionJobNow(): Promise<void> {
  await runTallyIngestionJob();
}

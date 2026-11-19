import cron from "node-cron";
import { pyClient } from "./pyClient";
import { isJobEnabled } from "./automationConfigClient";
import { OverlapGuard, pushRunHistory } from "./automationJobGuards";

const JOB_KEY = "dataIngestion";

/**
 * Isolated Data Ingestion Freshness scheduler — Phase 55.
 *
 * A SEPARATE file from services/scheduler.ts and the other isolated
 * schedulers (snapshotScheduler.ts, alertObservationScheduler.ts,
 * tallyIngestionScheduler.ts), following the exact isolation pattern those
 * already established: its own cron registration, its own start function,
 * its own status object. Imports nothing from those files; they import
 * nothing from this one.
 *
 * PID lock: reuses the existing single process-wide scheduler lock in
 * schedulerLock.ts — this file adds no lock of its own; index.ts starts it
 * only inside the same `if (acquireSchedulerLock())` block as every other
 * scheduler (Section 7's "only one active instance").
 *
 * Configurable interval (Section 7): DATA_INGESTION_REFRESH_CRON, a
 * standard 5-field cron expression. Falls back to a sensible default
 * (every 30 minutes) if unset or not a valid cron expression — an invalid
 * value must never crash startup or silently run every second.
 *
 * Bounded workload: this job calls a single POST that refreshes every
 * registered source once, each of which is itself a cheap hash compare
 * unless a real change is detected (fastapi_service/services/
 * data_ingestion.py's own idempotent no-op path) — no unbounded loop, no
 * per-record work here.
 *
 * Failure isolation: a data-ingestion refresh failure is recorded in this
 * file's own status only, exactly like tallyIngestionScheduler.ts's own
 * comment on this same point — it can never mark any other job's status
 * as failed, and this file calls none of them.
 *
 * Fix 2 (F2, 2026-11-12) — also refreshes the Data Accuracy report cache
 * (POST /data-accuracy/refresh) after each data-ingestion refresh, so
 * GET /api/data-accuracy/report can serve a near-instant cached result
 * instead of recomputing the full live Tally-comparison fan-out on every
 * page load (previously 11-25s+). Reuses THIS existing scheduler/cadence
 * rather than adding a new cron entry. Isolated the same way the rest of
 * this job already isolates failures: a failed report refresh is logged
 * and never affects dataIngestion's own lastResult/history above.
 */
const DEFAULT_SCHEDULE = "*/30 * * * *"; // every 30 minutes

function resolveSchedule(): string {
  const configured = process.env.DATA_INGESTION_REFRESH_CRON;
  if (configured && cron.validate(configured)) return configured;
  if (configured) {
    console.warn(`[dataIngestionScheduler] Invalid DATA_INGESTION_REFRESH_CRON=${JSON.stringify(configured)} — falling back to default (${DEFAULT_SCHEDULE}).`);
  }
  return DEFAULT_SCHEDULE;
}

const SCHEDULE = resolveSchedule();

type RefreshResult = "success" | "partial_error" | "error" | "skipped";

interface RunHistoryEntry {
  startedAt: string;
  result: RefreshResult;
  changedCount?: number;
  failedCount?: number;
  error?: string;
}

interface DataIngestionStatus {
  lastRun: string | null;
  lastSuccess: string | null;
  lastFailure: string | null;
  lastResult: RefreshResult | null;
  lastReason?: string;
  lastError?: string;
  changedCount?: number;
  failedCount?: number;
  notAvailableCount?: number;
  history: RunHistoryEntry[];
}

const status: DataIngestionStatus = {
  lastRun: null,
  lastSuccess: null,
  lastFailure: null,
  lastResult: null,
  history: [],
};
const overlapGuard = new OverlapGuard();

interface RefreshAllResponse {
  sources: Array<{ source_id: string; status: string; last_error?: string | null }>;
  changed_count: number;
  failed_count: number;
  not_available_count: number;
}

async function runDataIngestionJob(): Promise<void> {
  if (!overlapGuard.tryEnter()) {
    console.warn("[dataIngestionScheduler] skipped — a previous refresh is still running");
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
    const data = await pyClient.post<RefreshAllResponse>("/data-ingestion/refresh", {
      role: "md",
      triggered_by: "scheduler",
    });

    status.changedCount = data?.changed_count ?? 0;
    status.failedCount = data?.failed_count ?? 0;
    status.notAvailableCount = data?.not_available_count ?? 0;

    if ((data?.failed_count ?? 0) > 0) {
      status.lastResult = "partial_error";
      const failedIds = (data?.sources ?? []).filter((s) => s.status === "FAILED").map((s) => `${s.source_id}: ${s.last_error ?? "unknown error"}`);
      status.lastError = failedIds.join("; ");
      pushRunHistory(status.history, { startedAt: now, result: "partial_error", changedCount: status.changedCount, failedCount: status.failedCount, error: status.lastError });
    } else {
      status.lastResult = "success";
      status.lastSuccess = now;
      delete status.lastError;
      pushRunHistory(status.history, { startedAt: now, result: "success", changedCount: status.changedCount, failedCount: 0 });
    }

    // Fix 2 (F2) — isolated: a failure here must never change
    // dataIngestion's own status/history recorded just above.
    //
    // Fix, 2026-11-19 — this was sending {role: "md"} as the JSON BODY,
    // but FastAPI's refresh(role: str) (fastapi_service/routers/
    // data_accuracy.py) has no path/body annotation, so it's interpreted
    // as a QUERY parameter — the exact same convention every other
    // role-gated POST route in this app already uses (e.g.
    // stockManagerEmailFetchScheduler.ts's own
    // "/stock-manager-reports/email-fetch?role=md"). With no `role`
    // query param present, FastAPI correctly rejected every real call
    // with 422 Unprocessable Entity ("field required: role") — confirmed
    // live, 4 occurrences in logs/express_task.log. `role` now goes in
    // the URL query string, with an empty body, matching that
    // established convention.
    try {
      await pyClient.post("/data-accuracy/refresh?role=md", {}, 90_000);
    } catch (refreshErr: any) {
      console.warn("[dataIngestionScheduler] data-accuracy report refresh failed (isolated, non-fatal):", refreshErr.message);
    }
  } catch (err: any) {
    status.lastResult = "error";
    status.lastFailure = now;
    status.lastError = err.message;
    pushRunHistory(status.history, { startedAt: now, result: "error", error: err.message });
    console.warn("[dataIngestionScheduler] refresh run failed (isolated, non-fatal to other jobs):", err.message);
  } finally {
    overlapGuard.exit();
  }
}

let started = false;

export function startDataIngestionScheduler(): void {
  if (started) return;
  started = true;
  cron.schedule(SCHEDULE, () => void runDataIngestionJob());
  console.log(`Data ingestion scheduler started: freshness check + refresh (${SCHEDULE}) — isolated from other schedulers`);
}

export function getDataIngestionSchedulerStatus() {
  return { schedule: SCHEDULE, status };
}

export async function runDataIngestionJobNow(): Promise<void> {
  await runDataIngestionJob();
}

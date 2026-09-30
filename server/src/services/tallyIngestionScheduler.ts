import cron from "node-cron";
import { pyClient } from "./pyClient";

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
const SCHEDULE = "30 5 * * *"; // 5:30 AM daily — ahead of the 7am snapshot job

type TallyIngestionResult = "success" | "partial_error" | "unavailable" | "error";

interface TallyIngestionStatus {
  lastRun: string | null;
  lastSuccess: string | null;
  lastFailure: string | null;
  lastResult: TallyIngestionResult | null;
  lastError?: string;
  recordsFetched?: number;
  recordsAdded?: number;
  duplicatesSkipped?: number;
}

const status: TallyIngestionStatus = {
  lastRun: null,
  lastSuccess: null,
  lastFailure: null,
  lastResult: null,
};

interface IngestionResponse {
  status: "OK" | "PARTIAL_ERROR" | "TALLY_UNAVAILABLE";
  records_fetched: number;
  records_added: number;
  duplicates_skipped: number;
  errors: string[];
}

async function runTallyIngestionJob(): Promise<void> {
  const now = new Date().toISOString();
  status.lastRun = now;
  try {
    const data = await pyClient.post<IngestionResponse>("/tally-connect/ingest-historical", {
      role: "md",
      triggered_by: "scheduler",
    });

    status.recordsFetched = data?.records_fetched ?? 0;
    status.recordsAdded = data?.records_added ?? 0;
    status.duplicatesSkipped = data?.duplicates_skipped ?? 0;

    if (data?.status === "OK") {
      status.lastResult = "success";
      status.lastSuccess = now;
      delete status.lastError;
    } else if (data?.status === "TALLY_UNAVAILABLE") {
      status.lastResult = "unavailable";
      status.lastError = data?.errors?.[0];
    } else {
      status.lastResult = "partial_error";
      status.lastError = data?.errors?.join("; ");
    }
  } catch (err: any) {
    status.lastResult = "error";
    status.lastFailure = now;
    status.lastError = err.message;
    console.warn("[tallyIngestionScheduler] ingestion run failed (isolated, non-fatal to other jobs):", err.message);
  }
}

let started = false;

export function startTallyIngestionScheduler(): void {
  if (started) return;
  started = true;
  cron.schedule(SCHEDULE, () => void runTallyIngestionJob());
  console.log("Tally ingestion scheduler started: historical sync (5:30am) — isolated from other schedulers");
}

export function getTallyIngestionSchedulerStatus() {
  return { schedule: SCHEDULE, status };
}

export async function runTallyIngestionJobNow(): Promise<void> {
  await runTallyIngestionJob();
}

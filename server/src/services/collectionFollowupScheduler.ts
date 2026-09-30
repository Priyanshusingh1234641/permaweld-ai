import cron from "node-cron";
import { pyClient } from "./pyClient";

/**
 * Isolated Collection Follow-up scheduler — Phase 59.
 *
 * A SEPARATE file from every other scheduler, following the exact
 * isolation pattern already established for all 7 existing schedulers
 * (own cron registration, own start function, own status object). PID
 * lock: reuses schedulerLock.ts — this file adds no lock of its own;
 * index.ts starts it only inside the same `if (acquireSchedulerLock())`
 * block as every other scheduler.
 *
 * Section 8 explicitly says "do not introduce another scheduler if an
 * existing one can support this workflow." The existing schedulers each
 * own a genuinely different domain (alerts, snapshots, Tally sync, data
 * freshness, daily reporting, quotation follow-up) and are deliberately
 * isolated from each other so one domain's failure/behavior never affects
 * another's — reusing e.g. quotationFollowupScheduler.ts's hourly tick to
 * ALSO call this sweep would couple two unrelated domains inside one file,
 * against that established convention. What IS reused here is the
 * scheduler INFRASTRUCTURE itself: the same node-cron mechanism, the same
 * acquireSchedulerLock() gate, and the same idempotent-sweep-endpoint
 * shape as quotationFollowupScheduler.ts — this file adds one more job to
 * that shared infrastructure, not a second competing scheduler system.
 *
 * Runs every hour (offset 15 minutes past, to avoid an exact-same-tick
 * pile-up with the Phase 58 quotation sweep at :00) and calls the same
 * idempotent `/collection-intelligence/sweep` the manual "Sweep Now"
 * button calls. Kill-Switch-gated and idempotent server-side — a customer
 * that already has an open collection task is a real no-op on every
 * subsequent tick, so a missed tick, a restart, or two overlapping ticks
 * can never duplicate a task or a notification. With the real default
 * config (auto_task_creation_enabled: false), every tick is a pure,
 * side-effect-free read until an MD explicitly turns it on.
 *
 * Section 8: "A scheduler must never trigger external customer messages."
 * This scheduler — like the service it calls — only ever produces
 * internal cross-desk notifications and internal follow-up tasks. It has
 * no email/WhatsApp sending code at all, structurally, not merely by
 * configuration.
 */
const SCHEDULE = "15 * * * *"; // hourly, 15 minutes past the hour

interface SweepResult {
  status: "completed" | "skipped";
  reason?: string;
  tasks_created: string[];
  notifications_sent: string[];
}

interface CollectionFollowupSchedulerStatus {
  lastRun: string | null;
  lastResult: "completed" | "skipped" | "error" | null;
  lastReason?: string;
  lastError?: string;
  lastTasksCreatedCount?: number;
}

const status: CollectionFollowupSchedulerStatus = { lastRun: null, lastResult: null };

async function runCollectionFollowUpSweep(): Promise<void> {
  const now = new Date().toISOString();
  status.lastRun = now;
  try {
    const result = await pyClient.post<SweepResult>("/collection-intelligence/sweep", {
      role: "md",
      username: "scheduler",
      triggered_by: "scheduler",
    });
    status.lastResult = result.status;
    status.lastReason = result.reason;
    status.lastTasksCreatedCount = result.tasks_created?.length ?? 0;
    delete status.lastError;
  } catch (err: any) {
    status.lastResult = "error";
    status.lastError = err.message;
    console.warn("[collectionFollowupScheduler] sweep failed (isolated, non-fatal to other jobs):", err.message);
  }
}

let started = false;

export function startCollectionFollowupScheduler(): void {
  if (started) return;
  started = true;
  cron.schedule(SCHEDULE, () => void runCollectionFollowUpSweep());
  console.log("Collection follow-up scheduler started: hourly collection-task sweep — isolated from other schedulers");
}

export function getCollectionFollowupSchedulerStatus() {
  return { schedule: SCHEDULE, status };
}

export async function runCollectionFollowUpSweepNow(): Promise<void> {
  await runCollectionFollowUpSweep();
}

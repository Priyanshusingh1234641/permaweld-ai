import cron from "node-cron";
import { pyClient } from "./pyClient";
import { isJobEnabled } from "./automationConfigClient";
import { OverlapGuard, pushRunHistory } from "./automationJobGuards";
import { getScheduleFor } from "../config/scheduleConfig";

const JOB_KEY = "businessReportDigest";

/**
 * Isolated Daily Business Report digest scheduler — MASTER TASK v3, Part 6.
 *
 * Same isolation pattern as every other *Scheduler.ts file in this
 * codebase. 7 PM Mon-Sat per the task's own instruction (cron day-of-week
 * "1-6" = Monday..Saturday, Sunday excluded).
 *
 * TEST MODE ONLY, structurally: this job calls POST /business-report-
 * digest/queue-test-send, which only ever queues a record to the local
 * TEST MODE outbox (agent_core.notifications.test_mode_outbox) — there is
 * no code path from this endpoint to a real email/WhatsApp/SMS send
 * anywhere. Live sending stays OFF until the owner explicitly builds and
 * wires a real-send path on top of this (not done in this part, per the
 * task's own explicit instruction).
 *
 * Not routed through the Kill Switch / Approval Engine — same risk class
 * as snapshotScheduler.ts's daily capture (a local compute + local-file
 * write, never an external message or a business-record write).
 */
const SCHEDULE = getScheduleFor(JOB_KEY); // default: 7:00 PM, Monday through Saturday

interface RunHistoryEntry {
  startedAt: string;
  result: "success" | "skipped" | "error";
  reason?: string;
  error?: string;
}

interface BusinessReportDigestJobStatus {
  lastRun: string | null;
  lastResult: "success" | "skipped" | "error" | null;
  lastReason?: string;
  lastError?: string;
  lastOutboxId?: string;
  history: RunHistoryEntry[];
}

const status: BusinessReportDigestJobStatus = { lastRun: null, lastResult: null, history: [] };
const overlapGuard = new OverlapGuard();

interface QueueTestSendResponse {
  status: "OK";
  outbox_id: string;
  queued_at: string;
}

async function runBusinessReportDigestJob(): Promise<void> {
  if (!overlapGuard.tryEnter()) {
    console.warn("[businessReportDigestScheduler] skipped — a previous run is still in progress");
    return;
  }
  const now = new Date().toISOString();
  try {
    if (!(await isJobEnabled(JOB_KEY))) {
      status.lastRun = now;
      status.lastResult = "skipped";
      status.lastReason = "disabled";
      delete status.lastError;
      pushRunHistory(status.history, { startedAt: now, result: "skipped", reason: "disabled" });
      return;
    }
    delete status.lastReason;
    const data = await pyClient.post<QueueTestSendResponse>(
      `/business-report-digest/queue-test-send?role=md`,
      {}
    );
    status.lastRun = now;
    status.lastResult = "success";
    status.lastOutboxId = data?.outbox_id;
    delete status.lastError;
    pushRunHistory(status.history, { startedAt: now, result: "success" });
  } catch (err: any) {
    status.lastRun = now;
    status.lastResult = "error";
    status.lastError = err.message;
    pushRunHistory(status.history, { startedAt: now, result: "error", error: err.message });
    console.warn("[businessReportDigestScheduler] run failed (isolated, non-fatal):", err.message);
  } finally {
    overlapGuard.exit();
  }
}

let started = false;

export function startBusinessReportDigestScheduler(): void {
  if (started) return;
  started = true;
  cron.schedule(SCHEDULE, () => void runBusinessReportDigestJob());

  // Real-world finding, 2026-11-11: node-cron's own tick loop missed
  // every slot for hours that day, including (on a day it had already
  // fired) this job's own 7pm run — see automationJobGuards.ts's
  // shouldRunCatchUpNow() for the general startup-catch-up fix this
  // session applied to several other schedulers. DELIBERATELY NOT
  // applied here: FastAPI's own queue_test_send() (business_report_
  // digest_service.py) unconditionally appends a new TEST MODE outbox
  // record on every call, with no day-level dedup — a catch-up after a
  // same-day restart that happens after the normal 7pm tick already
  // queued one would queue a visible DUPLICATE entry. Never a real send
  // (TEST MODE only), but still the "noisy" case this fix is explicitly
  // meant to avoid, not just "wrong." Adding a same-day dedup to
  // queue_test_send() first would make this safe to catch up — real,
  // separate work, not bundled into this fix.
  console.log("Business report digest scheduler started: 7pm Mon-Sat, TEST MODE outbox only — isolated from other schedulers");
}

export function getBusinessReportDigestSchedulerStatus() {
  return { schedule: SCHEDULE, status };
}

export async function runBusinessReportDigestJobNow(): Promise<void> {
  await runBusinessReportDigestJob();
}

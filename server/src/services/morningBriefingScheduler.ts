import cron from "node-cron";
import { pyClient } from "./pyClient";
import { isJobEnabled } from "./automationConfigClient";
import { OverlapGuard, pushRunHistory, shouldRunCatchUpNow, waitForFastApiHealthy, withConnectionRefusedBackoff } from "./automationJobGuards";
import { getScheduleFor } from "../config/scheduleConfig";

const JOB_KEY = "morningBriefing";

/**
 * Isolated MD Morning Briefing scheduler — MASTER TASK v3, Part 6.
 *
 * Same isolation pattern as snapshotScheduler.ts/tallyIngestionScheduler.ts
 * — a separate file, its own cron registration, shares only `cron` and
 * `pyClient` with every other scheduled job in this codebase.
 *
 * This job only ever computes and CACHES today's briefing
 * (GET /morning-briefing/today is idempotent per IST calendar date — see
 * fastapi_service/services/morning_briefing_service.py) so it is ready
 * before the MD opens the app at 8:30. It never sends anything to anyone:
 * voice playback happens entirely client-side (the existing
 * useSpeechSynthesis() hook's own Sarvam/browser-fallback logic) when the
 * MD's own browser fetches this same endpoint. Disabling this job via the
 * Automation Center only delays WHEN the briefing is pre-computed — the
 * frontend's own on-demand fetch (see morning-briefing-announcer.tsx) would
 * still compute it lazily the first time the MD opens the app that day.
 *
 * Not routed through the Kill Switch / Approval Engine — same risk class as
 * snapshotScheduler.ts's daily capture (a local read/compute/cache, never
 * an external message or a business-record write).
 */
const SCHEDULE = getScheduleFor(JOB_KEY); // default: 8:30 AM daily

interface RunHistoryEntry {
  startedAt: string;
  result: "success" | "skipped" | "error";
  reason?: string;
  error?: string;
}

interface MorningBriefingJobStatus {
  lastRun: string | null;
  lastResult: "success" | "skipped" | "error" | null;
  lastReason?: string;
  lastError?: string;
  history: RunHistoryEntry[];
}

const status: MorningBriefingJobStatus = { lastRun: null, lastResult: null, history: [] };
const overlapGuard = new OverlapGuard();

async function runMorningBriefingJob(): Promise<void> {
  if (!overlapGuard.tryEnter()) {
    console.warn("[morningBriefingScheduler] skipped — a previous run is still in progress");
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
    await pyClient.get("/morning-briefing/today", { role: "md" });
    status.lastRun = now;
    status.lastResult = "success";
    delete status.lastError;
    pushRunHistory(status.history, { startedAt: now, result: "success" });
  } catch (err: any) {
    status.lastRun = now;
    status.lastResult = "error";
    status.lastError = err.message;
    pushRunHistory(status.history, { startedAt: now, result: "error", error: err.message });
    console.warn("[morningBriefingScheduler] run failed (isolated, non-fatal):", err.message);
  } finally {
    overlapGuard.exit();
  }
}

let started = false;

export function startMorningBriefingScheduler(): void {
  if (started) return;
  started = true;
  cron.schedule(SCHEDULE, () => void runMorningBriefingJob());

  // Real-world finding, 2026-11-11: node-cron's own tick loop missed
  // every slot for hours that day (confirmed via its own "missed
  // execution" warnings), including this job's own 8:30am run — and
  // node-cron never catches up a missed tick on its own. Unlike
  // snapshot/tallyIngestion/tenderDeadlineReminder, a catch-up here is
  // capped with a noon cutoff: GET /morning-briefing/today is itself
  // idempotent per IST calendar date (safe to call again), but the
  // CONTENT is framed as a "good morning" greeting — computing and
  // caching one mid-afternoon would be stale/wrong, not just late, so
  // past the cutoff this deliberately waits for tomorrow's normal tick
  // instead (the frontend's own on-demand fetch still covers today if
  // the MD opens the app before then).
  if (shouldRunCatchUpNow(SCHEDULE, new Date(), "12:00")) {
    console.log("[morningBriefingScheduler] today's 8:30am slot already passed (before the noon cutoff) — running a one-time startup catch-up");
    void waitForFastApiHealthy().then(() => withConnectionRefusedBackoff(async () => {
      await runMorningBriefingJob();
      return { connectionRefused: status.lastError?.includes("ECONNREFUSED") ?? false };
    }));
  }

  console.log("Morning briefing scheduler started: pre-computes the MD's 8:30am briefing — isolated from other schedulers");
}

export function getMorningBriefingSchedulerStatus() {
  return { schedule: SCHEDULE, status };
}

export async function runMorningBriefingJobNow(): Promise<void> {
  await runMorningBriefingJob();
}

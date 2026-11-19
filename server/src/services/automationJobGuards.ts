// Phase 64 — shared, cross-cutting helpers for every scheduler file
// (server/src/services/*Scheduler.ts). Deliberately NOT a generic
// "job runner" wrapper: each scheduler's own run function keeps its own
// domain-specific status fields (lastSummary, lastTasksCreatedCount,
// etc. — see scheduler.routes.ts's own comment on why those are never
// forced into one lossy common shape). This file only factors out the
// THREE pieces that genuinely are identical across every scheduler:
// overlap protection, bounded run history, and the enabled/disabled
// check (the last one is a thin proxy to the real store, which lives in
// Python — see automationConfigClient.ts — so Claude's own automation-
// control tool and every TS scheduler always read the exact same flag,
// never two independently-drifting copies).

// ---------------------------------------------------------------------------
// Overlap protection (Phase 64 brief: "Protection against overlapping
// executions"). A plain boolean, not a lock file — these are all
// single-process, in-memory schedulers already guarded against
// cross-PROCESS duplication by schedulerLock.ts; this guards against two
// overlapping INVOCATIONS within the same process (a slow tick still
// running when the next cron fire lands, or a manual "Run Now" click
// landing mid-tick).
// ---------------------------------------------------------------------------
export class OverlapGuard {
  private running = false;

  /** Returns true and marks the job running if no run is already in
   * progress; returns false (caller must skip, not queue or block) if one
   * already is. */
  tryEnter(): boolean {
    if (this.running) return false;
    this.running = true;
    return true;
  }

  exit(): void {
    this.running = false;
  }

  get isRunning(): boolean {
    return this.running;
  }
}

// ---------------------------------------------------------------------------
// Bounded run history (Phase 64 brief: "Run history and audit trail").
// Each scheduler keeps its own typed history array (so e.g.
// alertObservationScheduler's entries can carry lastSummary-shaped detail
// while collectionFollowupScheduler's carry tasksCreatedCount) — this
// helper only owns the generic "push newest first, cap at N" mechanics.
// ---------------------------------------------------------------------------
export const MAX_RUN_HISTORY = 10;

export function pushRunHistory<T>(history: T[], entry: T, max: number = MAX_RUN_HISTORY): void {
  history.unshift(entry);
  if (history.length > max) history.length = max;
}

// ---------------------------------------------------------------------------
// Startup catch-up check — real-world finding: node-cron's own tick loop
// can fall behind by hours if this process's event loop goes unserviced
// for a stretch (confirmed live, 2026-11-11, via node-cron's own "missed
// execution" warnings for every 5-minute slot between ~08:35 and 12:40
// IST, including the stock-manager email fetch's own 10:30 and 12:30
// triggers) — by design, node-cron never catches up a missed tick on its
// own; a missed fire just doesn't happen until the next day's identical
// tick. For an idempotent job (safe to call again, or late, with no bad
// effect), silently waiting a full extra day is the wrong default.
//
// Deliberately NOT a general cron parser — every real schedule in this
// app (server/src/config/scheduleConfig.ts's own DEFAULT_SCHEDULES) is
// always the 5-field shape "minute hour * * weekday-list", day-of-month
// and month always "*". Returns `false` (never assume passed) for
// anything outside that exact shape, so a future schedule this helper
// doesn't understand never triggers a false catch-up.
// ---------------------------------------------------------------------------
export function hasSimpleCronTimePassedToday(cronExpr: string, now: Date): boolean {
  const parts = cronExpr.trim().split(/\s+/);
  if (parts.length !== 5) return false;
  const [minuteStr, hourStr, dom, month, weekdayStr] = parts;
  if (dom !== "*" || month !== "*") return false;

  const minute = Number(minuteStr);
  const hour = Number(hourStr);
  if (!Number.isInteger(minute) || !Number.isInteger(hour)) return false;

  if (weekdayStr !== "*") {
    const allowedWeekdays = new Set<number>();
    for (const token of weekdayStr.split(",")) {
      const range = token.split("-").map(Number);
      if (range.length === 1 && Number.isInteger(range[0])) {
        allowedWeekdays.add(range[0]);
      } else if (range.length === 2 && range.every((n) => Number.isInteger(n))) {
        for (let d = range[0]; d <= range[1]; d++) allowedWeekdays.add(d);
      } else {
        return false; // unrecognized token — never assume passed
      }
    }
    if (!allowedWeekdays.has(now.getDay())) return false; // 0=Sunday..6=Saturday, matches cron's own convention
  }

  const scheduledMinutesSinceMidnight = hour * 60 + minute;
  const nowMinutesSinceMidnight = now.getHours() * 60 + now.getMinutes();
  return nowMinutesSinceMidnight >= scheduledMinutesSinceMidnight;
}

// ---------------------------------------------------------------------------
// shouldRunCatchUpNow — the ONE shared entry point every scheduler's own
// startup catch-up check calls (no duplicate "has the time passed, and is
// it still worth doing" logic per file). Builds on
// hasSimpleCronTimePassedToday() above, adding an OPTIONAL cutoff: even
// once today's scheduled slot has passed, a catch-up is only "still worth
// doing" up to `cutoffTime` ("HH:mm", 24h, local) — past that, the
// content itself would be wrong, not just late (e.g. a "good morning"
// briefing computed mid-afternoon; see morningBriefingScheduler.ts's own
// call site). Omit `cutoffTime` for jobs where a late run is never wrong,
// only late (snapshot, tallyIngestion, tenderDeadlineReminder,
// stockManagerEmailFetch — all idempotent-by-day server-side, confirmed
// by reading each one's own real ingestion/dedup logic before wiring
// this in).
//
// Deliberately NOT applied to every scheduler — see each excluded
// scheduler's own comment for why:
//   - server/src/services/scheduler.ts's 3 core jobs (dailyAlertCheck,
//     eveningSummary, autoStockReport): each calls POST /notifications/
//     send-email or /send-stock-report directly, with NO day-level dedup
//     anywhere in that path — a catch-up after a restart that happens
//     later the SAME day a normal tick already fired would send a real
//     duplicate email. Fixing that needs a day-level send-dedup added to
//     those endpoints first — real, separate work, not safe to bundle
//     into a catch-up fix.
//   - businessReportDigestScheduler.ts: queue_test_send() (FastAPI)
//     unconditionally appends a new TEST MODE outbox record every call,
//     no dedup — a catch-up would queue a visible duplicate entry.
//   - Every hourly/sub-daily job (alertObservation, quotationFollowup,
//     collectionFollowup, dataIngestion, dailyReport): missing one tick
//     is low-stakes and self-corrects at the next tick within the hour;
//     "catch up once per day" doesn't map cleanly onto a cadence shorter
//     than a day. dailyReportScheduler.ts is additionally already
//     self-healing by design (it re-checks "has the configured send time
//     arrived yet" on every 5-minute tick, regardless of which specific
//     tick fires it).
// ---------------------------------------------------------------------------
export function shouldRunCatchUpNow(cronExpr: string, now: Date, cutoffTime?: string): boolean {
  if (!hasSimpleCronTimePassedToday(cronExpr, now)) return false;
  if (!cutoffTime) return true;

  const [cutoffHourStr, cutoffMinuteStr] = cutoffTime.split(":");
  const cutoffHour = Number(cutoffHourStr);
  const cutoffMinute = Number(cutoffMinuteStr);
  if (!Number.isInteger(cutoffHour) || !Number.isInteger(cutoffMinute)) return true; // malformed cutoff — fail open to "still catch up" rather than silently never catching up

  const cutoffMinutesSinceMidnight = cutoffHour * 60 + cutoffMinute;
  const nowMinutesSinceMidnight = now.getHours() * 60 + now.getMinutes();
  return nowMinutesSinceMidnight <= cutoffMinutesSinceMidnight;
}

// ---------------------------------------------------------------------------
// withConnectionRefusedBackoff — real-world finding, 2026-11-11: a startup
// catch-up call (stockManagerEmailFetchScheduler's own) failed with
// "connect ECONNREFUSED 127.0.0.1:8000" because Express started listening
// slightly before FastAPI had finished booting. pyClient.ts's own
// withRetry() already retries once after a flat 300ms for every NORMAL
// runtime call — not enough for a multi-second FastAPI boot, and widening
// that global policy would affect every other call this app makes, not
// just this one-time startup race. Scoped to ONLY the startup catch-up
// path: each scheduler supplies its own `attempt()` (calling its own run
// function, then reporting whether ITS OWN status came back with a
// connection-refused error, using its own status shape) — the shared part
// is only the retry/backoff loop, never a job's own status logic.
// ---------------------------------------------------------------------------
export async function withConnectionRefusedBackoff(
  attempt: () => Promise<{ connectionRefused: boolean }>,
  delaysMs: number[] = [2000, 5000, 10000]
): Promise<void> {
  for (const delayMs of delaysMs) {
    const { connectionRefused } = await attempt();
    if (!connectionRefused) return;
    await new Promise((r) => setTimeout(r, delayMs));
  }
  await attempt(); // final attempt — whatever happens, happens; the caller's own status already records it
}

// ---------------------------------------------------------------------------
// waitForFastApiHealthy — fix, 2026-11-19: withConnectionRefusedBackoff's
// own [2000, 5000, 10000]ms budget (~17s total) was confirmed NOT enough
// in practice — every startup catch-up across every scheduler below kept
// failing with ECONNREFUSED the week of 2026-11-13..19, because this
// process (Express) was ready well before FastAPI finished booting,
// worse after a cold boot following days of sleep than the few-second
// race the original fix was sized for. This polls the real GET /health
// endpoint directly (via pyClient, the same shared HTTP client every
// other FastAPI call in this app already uses) every 2s for up to 5
// minutes, so a catch-up actually waits for FastAPI to be ready instead
// of guessing a short fixed backoff. Every startup catch-up below now
// calls this FIRST, then still runs its existing
// withConnectionRefusedBackoff-wrapped attempt as a second, narrower
// safety net for the rare case a specific route races FastAPI's last
// moment of startup even after /health itself answers.
//
// Returns true once healthy, false if the full budget elapses without
// success — the caller proceeds either way (an exhausted wait still
// attempts the real catch-up once, via the existing backoff wrapper,
// rather than silently giving up and waiting for tomorrow).
// ---------------------------------------------------------------------------
export async function waitForFastApiHealthy(maxWaitMs = 5 * 60 * 1000, pollIntervalMs = 2000): Promise<boolean> {
  const { pyClient } = await import("./pyClient");
  const deadline = Date.now() + maxWaitMs;
  for (;;) {
    try {
      await pyClient.get("/health");
      return true;
    } catch {
      if (Date.now() + pollIntervalMs > deadline) return false;
      await new Promise((r) => setTimeout(r, pollIntervalMs));
    }
  }
}

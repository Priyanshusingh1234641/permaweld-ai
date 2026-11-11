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

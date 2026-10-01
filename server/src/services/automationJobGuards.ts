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

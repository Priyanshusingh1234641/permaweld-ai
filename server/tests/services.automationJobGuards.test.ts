import { describe, expect, it } from "vitest";
import { OverlapGuard, hasSimpleCronTimePassedToday, pushRunHistory, MAX_RUN_HISTORY } from "../src/services/automationJobGuards";

// Phase 64 — pure unit tests for the shared cross-cutting helpers every
// scheduler file now uses (overlap protection + bounded run history).

describe("OverlapGuard", () => {
  it("allows entry when not already running", () => {
    const guard = new OverlapGuard();
    expect(guard.isRunning).toBe(false);
    expect(guard.tryEnter()).toBe(true);
    expect(guard.isRunning).toBe(true);
  });

  it("refuses a second entry while the first is still running", () => {
    const guard = new OverlapGuard();
    expect(guard.tryEnter()).toBe(true);
    expect(guard.tryEnter()).toBe(false); // overlapping run correctly refused
  });

  it("allows entry again after exit", () => {
    const guard = new OverlapGuard();
    guard.tryEnter();
    guard.exit();
    expect(guard.isRunning).toBe(false);
    expect(guard.tryEnter()).toBe(true);
  });

  it("each guard instance is independent — one job's overlap never blocks another's", () => {
    const guardA = new OverlapGuard();
    const guardB = new OverlapGuard();
    expect(guardA.tryEnter()).toBe(true);
    expect(guardB.tryEnter()).toBe(true); // unaffected by guardA's state
  });
});

describe("pushRunHistory", () => {
  it("adds the newest entry at the front", () => {
    const history: string[] = [];
    pushRunHistory(history, "first");
    pushRunHistory(history, "second");
    expect(history).toEqual(["second", "first"]);
  });

  it("caps at the default MAX_RUN_HISTORY, dropping the oldest entries", () => {
    const history: number[] = [];
    for (let i = 0; i < MAX_RUN_HISTORY + 5; i++) pushRunHistory(history, i);
    expect(history).toHaveLength(MAX_RUN_HISTORY);
    expect(history[0]).toBe(MAX_RUN_HISTORY + 4); // most recent kept
    expect(history[history.length - 1]).toBe(5); // oldest surviving entry
  });

  it("respects a custom max", () => {
    const history: number[] = [];
    for (let i = 0; i < 5; i++) pushRunHistory(history, i, 3);
    expect(history).toHaveLength(3);
  });
});

// MASTER TASK v4 — real-world finding, 2026-11-11: node-cron missed every
// tick (including the stock-manager email fetch's own 10:30/12:30 slots)
// after this process's event loop went unserviced for a stretch, and
// node-cron never catches up a missed tick on its own. This startup
// catch-up helper is what closes that gap for an idempotent job.
describe("hasSimpleCronTimePassedToday", () => {
  // Wed Nov 11 2026 is a real weekday within "1-6" (Mon-Sat); Sun Nov 15
  // 2026 is a real Sunday, outside it. getDay(): Sun=0 .. Sat=6.
  const wedBeforeTime = new Date(2026, 10, 11, 10, 29);
  const wedAtTime = new Date(2026, 10, 11, 10, 30);
  const wedLongAfterTime = new Date(2026, 10, 11, 14, 10);
  const sundayAfterTime = new Date(2026, 10, 15, 14, 10);

  it("is false before the scheduled minute on an allowed weekday", () => {
    expect(hasSimpleCronTimePassedToday("30 10 * * 1-6", wedBeforeTime)).toBe(false);
  });

  it("is true exactly at the scheduled minute", () => {
    expect(hasSimpleCronTimePassedToday("30 10 * * 1-6", wedAtTime)).toBe(true);
  });

  it("is true well after the scheduled time, same day", () => {
    expect(hasSimpleCronTimePassedToday("30 10 * * 1-6", wedLongAfterTime)).toBe(true);
  });

  it("is false on a weekday not in the allowed list, even well past the time", () => {
    expect(hasSimpleCronTimePassedToday("30 10 * * 1-6", sundayAfterTime)).toBe(false);
  });

  it("treats a bare '*' weekday field as every day", () => {
    expect(hasSimpleCronTimePassedToday("0 9 * * *", sundayAfterTime)).toBe(true);
  });

  it("supports a comma-separated weekday list, not just a range", () => {
    expect(hasSimpleCronTimePassedToday("0 9 * * 1,3,5", wedLongAfterTime)).toBe(true);
    expect(hasSimpleCronTimePassedToday("0 9 * * 1,3,5", sundayAfterTime)).toBe(false);
  });

  it("refuses (returns false) for any day-of-month or month field other than '*' — never guesses", () => {
    expect(hasSimpleCronTimePassedToday("30 10 1 * 1-6", wedLongAfterTime)).toBe(false);
    expect(hasSimpleCronTimePassedToday("30 10 * 11 1-6", wedLongAfterTime)).toBe(false);
  });

  it("refuses an unrecognized weekday token rather than assuming it matches", () => {
    expect(hasSimpleCronTimePassedToday("30 10 * * mon-fri", wedLongAfterTime)).toBe(false);
  });

  it("refuses an expression that isn't exactly 5 fields", () => {
    expect(hasSimpleCronTimePassedToday("30 10 * *", wedLongAfterTime)).toBe(false);
    expect(hasSimpleCronTimePassedToday("*/5 * * * * *", wedLongAfterTime)).toBe(false);
  });
});

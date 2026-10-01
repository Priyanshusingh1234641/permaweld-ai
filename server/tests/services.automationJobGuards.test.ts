import { describe, expect, it } from "vitest";
import { OverlapGuard, pushRunHistory, MAX_RUN_HISTORY } from "../src/services/automationJobGuards";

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

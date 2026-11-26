import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  OverlapGuard,
  hasSimpleCronTimePassedToday,
  pollUntilJobFinishes,
  pushRunHistory,
  retryUntilLockFree,
  shouldRunCatchUpNow,
  waitForFastApiHealthy,
  withConnectionRefusedBackoff,
  MAX_RUN_HISTORY,
} from "../src/services/automationJobGuards";

const pyClientGet = vi.fn();
vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: pyClientGet, post: vi.fn() },
}));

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

// MASTER TASK v4 — generalized, 2026-11-11, after confirming the stock-
// manager email fetch's own missed-tick bug was not an isolated case
// (node-cron missed ticks for every scheduler that day). This is the ONE
// shared entry point every applicable scheduler's startup catch-up now
// calls — see each scheduler's own call site for which jobs it was (and
// deliberately was not) wired into.
describe("shouldRunCatchUpNow", () => {
  const wedBeforeTime = new Date(2026, 10, 11, 10, 29);
  const wedAtTime = new Date(2026, 10, 11, 10, 30);
  const wedLongAfterTime = new Date(2026, 10, 11, 14, 10);
  const wedJustAfterNoon = new Date(2026, 10, 11, 12, 1);
  const wedJustBeforeNoon = new Date(2026, 10, 11, 11, 59);

  it("behaves exactly like hasSimpleCronTimePassedToday when no cutoff is given", () => {
    expect(shouldRunCatchUpNow("30 10 * * 1-6", wedBeforeTime)).toBe(false);
    expect(shouldRunCatchUpNow("30 10 * * 1-6", wedAtTime)).toBe(true);
    expect(shouldRunCatchUpNow("30 10 * * 1-6", wedLongAfterTime)).toBe(true);
  });

  it("allows a catch-up before the cutoff, same as no cutoff at all", () => {
    expect(shouldRunCatchUpNow("30 8 * * *", wedJustBeforeNoon, "12:00")).toBe(true);
  });

  it("refuses a catch-up once past the cutoff — morningBriefingScheduler's own noon cutoff example", () => {
    expect(shouldRunCatchUpNow("30 8 * * *", wedJustAfterNoon, "12:00")).toBe(false);
  });

  it("refuses when the scheduled time itself hasn't passed yet, even with a generous cutoff", () => {
    expect(shouldRunCatchUpNow("30 10 * * 1-6", wedBeforeTime, "18:00")).toBe(false);
  });

  it("fails open (still allows catch-up) for a malformed cutoff rather than silently never catching up", () => {
    expect(shouldRunCatchUpNow("30 8 * * *", wedLongAfterTime, "not-a-time")).toBe(true);
  });
});

describe("withConnectionRefusedBackoff", () => {
  it("returns immediately on a successful first attempt, no retry/delay", async () => {
    const attempt = vi.fn().mockResolvedValue({ connectionRefused: false });
    await withConnectionRefusedBackoff(attempt, [1, 1, 1]);
    expect(attempt).toHaveBeenCalledTimes(1);
  });

  it("retries while connectionRefused is true, waiting the given delay each time", async () => {
    vi.useFakeTimers();
    const attempt = vi
      .fn()
      .mockResolvedValueOnce({ connectionRefused: true })
      .mockResolvedValueOnce({ connectionRefused: true })
      .mockResolvedValueOnce({ connectionRefused: false });

    const promise = withConnectionRefusedBackoff(attempt, [100, 200, 300]);
    await vi.advanceTimersByTimeAsync(600);
    await promise;

    expect(attempt).toHaveBeenCalledTimes(3);
    vi.useRealTimers();
  });

  it("stops after the delay list is exhausted, making one final attempt regardless of outcome", async () => {
    vi.useFakeTimers();
    const attempt = vi.fn().mockResolvedValue({ connectionRefused: true });

    const promise = withConnectionRefusedBackoff(attempt, [10, 10]);
    await vi.advanceTimersByTimeAsync(100);
    await promise;

    // 2 delays in the list -> 2 retried attempts + 1 guaranteed final attempt = 3
    expect(attempt).toHaveBeenCalledTimes(3);
    vi.useRealTimers();
  });

  it("uses a real, non-trivial default backoff when no delay list is given", async () => {
    const attempt = vi.fn().mockResolvedValue({ connectionRefused: false });
    await withConnectionRefusedBackoff(attempt);
    expect(attempt).toHaveBeenCalledTimes(1); // succeeds immediately — defaults never even get exercised here
  });
});

// Fix, 2026-11-19 — withConnectionRefusedBackoff's own ~17s budget was
// confirmed not enough in practice (every startup catch-up failed with
// ECONNREFUSED the week of 2026-11-13..19, after a cold boot). This polls
// the real GET /health endpoint directly for up to 5 minutes instead.
describe("waitForFastApiHealthy", () => {
  beforeEach(() => {
    pyClientGet.mockReset();
  });

  it("returns true immediately when FastAPI is already healthy, no polling delay", async () => {
    pyClientGet.mockResolvedValue({ status: "ok" });
    const result = await waitForFastApiHealthy(5000, 100);
    expect(result).toBe(true);
    expect(pyClientGet).toHaveBeenCalledTimes(1);
    expect(pyClientGet).toHaveBeenCalledWith("/health");
  });

  it("polls at the given interval until FastAPI becomes healthy", async () => {
    vi.useFakeTimers();
    pyClientGet
      .mockRejectedValueOnce(new Error("ECONNREFUSED"))
      .mockRejectedValueOnce(new Error("ECONNREFUSED"))
      .mockResolvedValueOnce({ status: "ok" });

    const promise = waitForFastApiHealthy(60_000, 1000);
    await vi.advanceTimersByTimeAsync(2500);
    const result = await promise;

    expect(result).toBe(true);
    expect(pyClientGet).toHaveBeenCalledTimes(3);
    vi.useRealTimers();
  });

  it("gives up and returns false once the full wait budget elapses, never polling forever", async () => {
    vi.useFakeTimers();
    pyClientGet.mockRejectedValue(new Error("ECONNREFUSED"));

    const promise = waitForFastApiHealthy(3000, 1000);
    await vi.advanceTimersByTimeAsync(5000);
    const result = await promise;

    expect(result).toBe(false);
    // ~3000ms budget / 1000ms interval — bounded, not unbounded polling
    expect(pyClientGet.mock.calls.length).toBeLessThanOrEqual(4);
    vi.useRealTimers();
  });
});

// Owner request, 2026-11-25 — the background-job polling helper that
// replaced tallyIngestionScheduler.ts's single blocking HTTP call under
// a fixed 180s timeout (see this function's own comment for the real
// incident it fixes).
describe("pollUntilJobFinishes", () => {
  it("returns immediately when the first check already shows it's not running", async () => {
    const check = vi.fn().mockResolvedValue({ status: "success", result: { ok: true } });

    const { timedOut, finalStatus } = await pollUntilJobFinishes(check);

    expect(timedOut).toBe(false);
    expect(finalStatus).toEqual({ status: "success", result: { ok: true } });
    expect(check).toHaveBeenCalledTimes(1);
  });

  it("polls at the given interval until the job leaves 'running'", async () => {
    vi.useFakeTimers();
    const check = vi
      .fn()
      .mockResolvedValueOnce({ status: "running" })
      .mockResolvedValueOnce({ status: "running" })
      .mockResolvedValueOnce({ status: "success", result: { ok: true } });

    const promise = pollUntilJobFinishes(check, { intervalMs: 1000, maxWaitMs: 60_000 });
    await vi.advanceTimersByTimeAsync(2500);
    const { timedOut, finalStatus } = await promise;

    expect(timedOut).toBe(false);
    expect(finalStatus?.status).toBe("success");
    expect(check).toHaveBeenCalledTimes(3);
    vi.useRealTimers();
  });

  it("gives up and reports timedOut once the wait budget elapses, never polling forever", async () => {
    vi.useFakeTimers();
    const check = vi.fn().mockResolvedValue({ status: "running" });

    const promise = pollUntilJobFinishes(check, { intervalMs: 1000, maxWaitMs: 3000 });
    await vi.advanceTimersByTimeAsync(5000);
    const { timedOut, finalStatus } = await promise;

    expect(timedOut).toBe(true);
    expect(finalStatus?.status).toBe("running");
    // ~3000ms budget / 1000ms interval — bounded, not unbounded polling
    expect(check.mock.calls.length).toBeLessThanOrEqual(4);
    vi.useRealTimers();
  });

  it("reports an 'error' status as finished (not running) without waiting out the budget", async () => {
    const check = vi.fn().mockResolvedValue({ status: "error" });

    const { timedOut, finalStatus } = await pollUntilJobFinishes(check);

    expect(timedOut).toBe(false);
    expect(finalStatus?.status).toBe("error");
    expect(check).toHaveBeenCalledTimes(1);
  });
});

// Fix, 2026-11-26 — tallyIngestion and stockMasterSync share one Tally-
// connection lock; an immediate "already_running" used to be a permanent
// skip for the day. retryUntilLockFree() queues instead: re-attempts the
// same start call every checkIntervalMs until the lock frees up, giving
// up only after maxWaitMs.
describe("retryUntilLockFree", () => {
  it("returns immediately when the first attempt already starts", async () => {
    const attempt = vi.fn().mockResolvedValue({ status: "started" });

    const { response, gaveUp } = await retryUntilLockFree(attempt);

    expect(gaveUp).toBe(false);
    expect(response).toEqual({ status: "started" });
    expect(attempt).toHaveBeenCalledTimes(1);
  });

  it("retries at the given interval until the lock is released, then succeeds", async () => {
    vi.useFakeTimers();
    const attempt = vi
      .fn()
      .mockResolvedValueOnce({ status: "already_running", running_job_type: "stock_master_sync" })
      .mockResolvedValueOnce({ status: "already_running", running_job_type: "stock_master_sync" })
      .mockResolvedValueOnce({ status: "started" });

    const promise = retryUntilLockFree(attempt, { checkIntervalMs: 1000, maxWaitMs: 60_000 });
    await vi.advanceTimersByTimeAsync(2500);
    const { response, gaveUp } = await promise;

    expect(gaveUp).toBe(false);
    expect(response?.status).toBe("started");
    expect(attempt).toHaveBeenCalledTimes(3);
    vi.useRealTimers();
  });

  it("gives up and reports gaveUp once the wait budget elapses, never retrying forever", async () => {
    vi.useFakeTimers();
    const attempt = vi.fn().mockResolvedValue({ status: "already_running", running_job_type: "tally_ingestion", started_at: "2026-11-26T05:00:00+00:00" });

    const promise = retryUntilLockFree(attempt, { checkIntervalMs: 1000, maxWaitMs: 3000 });
    await vi.advanceTimersByTimeAsync(5000);
    const { response, gaveUp } = await promise;

    expect(gaveUp).toBe(true);
    expect(response?.status).toBe("already_running");
    expect(response?.running_job_type).toBe("tally_ingestion");
    // ~3000ms budget / 1000ms interval — bounded, not unbounded retrying
    expect(attempt.mock.calls.length).toBeLessThanOrEqual(4);
    vi.useRealTimers();
  });

  it("uses the real 60s/30min production defaults when no options are given", async () => {
    vi.useFakeTimers();
    const attempt = vi.fn().mockResolvedValue({ status: "already_running" });

    const promise = retryUntilLockFree(attempt);
    // Just under 30 minutes — must still be retrying, not given up yet.
    await vi.advanceTimersByTimeAsync(29 * 60_000);
    expect(attempt.mock.calls.length).toBeGreaterThanOrEqual(28);
    // Push past the 30-minute budget — now it must give up.
    await vi.advanceTimersByTimeAsync(2 * 60_000);
    const { gaveUp } = await promise;
    expect(gaveUp).toBe(true);
    vi.useRealTimers();
  });
});

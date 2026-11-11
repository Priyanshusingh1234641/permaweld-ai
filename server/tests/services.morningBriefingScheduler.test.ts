import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// MASTER TASK v3, Part 6 — MD Morning Briefing scheduler. Uses
// runMorningBriefingJobNow() (never startMorningBriefingScheduler(),
// which would register a real cron timer), matching
// services.snapshotScheduler.test.ts's own convention.

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: pyClientGet, post: pyClientPost },
}));

describe("morningBriefingScheduler", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
    vi.doUnmock("node-cron");
    vi.useRealTimers();
    pyClientPost.mockResolvedValue({ jobs: {} }); // isJobEnabled's own automation-config call — defaults enabled
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("calls the idempotent today endpoint with role=md and records success", async () => {
    pyClientGet.mockResolvedValue({ status: "OK", date: "2026-10-09", spoken_text: "Good morning." });
    const { runMorningBriefingJobNow, getMorningBriefingSchedulerStatus } = await import("../src/services/morningBriefingScheduler");

    await runMorningBriefingJobNow();

    expect(pyClientGet).toHaveBeenCalledWith("/morning-briefing/today", { role: "md" });
    expect(getMorningBriefingSchedulerStatus().status.lastResult).toBe("success");
  });

  it("records a failure in its own isolated status, never throwing", async () => {
    pyClientGet.mockRejectedValue(new Error("fastapi down"));
    const { runMorningBriefingJobNow, getMorningBriefingSchedulerStatus } = await import("../src/services/morningBriefingScheduler");

    await runMorningBriefingJobNow();

    const { status } = getMorningBriefingSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("fastapi down");
  });

  it("is skipped when disabled via the Automation Center", async () => {
    pyClientPost.mockResolvedValue({ jobs: { morningBriefing: { enabled: false } } });
    const { runMorningBriefingJobNow, getMorningBriefingSchedulerStatus } = await import("../src/services/morningBriefingScheduler");

    await runMorningBriefingJobNow();

    expect(pyClientGet).not.toHaveBeenCalled();
    expect(getMorningBriefingSchedulerStatus().status.lastResult).toBe("skipped");
  });

  it("a second overlapping run is skipped while the first is still in flight", async () => {
    let resolveFirst!: (v: unknown) => void;
    pyClientGet.mockImplementation(() => new Promise((resolve) => (resolveFirst = resolve)));
    const { runMorningBriefingJobNow } = await import("../src/services/morningBriefingScheduler");

    const firstRun = runMorningBriefingJobNow();
    while (!resolveFirst) await new Promise((r) => setTimeout(r, 0));
    const secondRun = runMorningBriefingJobNow();
    resolveFirst({ status: "OK" });
    await Promise.all([firstRun, secondRun]);

    expect(pyClientGet).toHaveBeenCalledTimes(1);
  });

  // MASTER TASK v4 — generalized startup catch-up, 2026-11-11. Unlike the
  // other schedulers this was applied to, morningBriefing gets a noon
  // cutoff: the content itself (a "good morning" framing) would be
  // stale/wrong computed mid-afternoon, not just late.
  it("runs a catch-up on startup when 8:30am has passed and it's still before noon", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 10, 11, 9, 0)); // Wed Nov 11 2026, 9:00 AM
    const scheduleMock = vi.fn();
    vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
    pyClientGet.mockResolvedValue({ status: "OK", date: "2026-11-11", spoken_text: "Good morning." });
    const { startMorningBriefingScheduler, getMorningBriefingSchedulerStatus } = await import("../src/services/morningBriefingScheduler");

    startMorningBriefingScheduler();
    await vi.advanceTimersByTimeAsync(50);

    expect(pyClientGet).toHaveBeenCalledWith("/morning-briefing/today", { role: "md" });
    expect(getMorningBriefingSchedulerStatus().status.lastResult).toBe("success");
  });

  it("does NOT run a catch-up on startup once past the noon cutoff, even though 8:30am has passed", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 10, 11, 14, 10)); // Wed Nov 11 2026, 2:10 PM
    const scheduleMock = vi.fn();
    vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
    const { startMorningBriefingScheduler, getMorningBriefingSchedulerStatus } = await import("../src/services/morningBriefingScheduler");

    startMorningBriefingScheduler();
    await vi.advanceTimersByTimeAsync(50);

    expect(pyClientGet).not.toHaveBeenCalled();
    expect(getMorningBriefingSchedulerStatus().status.lastRun).toBeNull();
  });
});

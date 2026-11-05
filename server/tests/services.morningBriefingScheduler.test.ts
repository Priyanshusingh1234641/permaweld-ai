import { beforeEach, describe, expect, it, vi } from "vitest";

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
    pyClientPost.mockResolvedValue({ jobs: {} }); // isJobEnabled's own automation-config call — defaults enabled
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
});

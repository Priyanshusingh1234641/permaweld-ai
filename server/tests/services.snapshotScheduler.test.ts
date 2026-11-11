import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Phase 23 — Continuous Learning Foundation. Locks in the one behavior
// change made to snapshotScheduler.ts: each real snapshot-job tick now
// also calls /learning/evidence/capture-recommendations, and a failure
// there must never affect the snapshot job's own success/error status —
// snapshot capture remains the more established, more critical write.
// Uses runSnapshotJobNow() (never startSnapshotScheduler(), which would
// register a real cron timer), matching services.scheduler.test.ts's own
// existing convention for testing a scheduled job's logic in isolation.

const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: vi.fn() },
}));

describe("snapshotScheduler — recommendation evidence capture", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
    vi.doUnmock("node-cron");
    vi.useRealTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("calls capture-recommendations after a successful snapshot capture", async () => {
    pyClientPost.mockResolvedValue({ snapshot_date: "2026-09-07" });
    const { runSnapshotJobNow, getSnapshotSchedulerStatus } = await import("../src/services/snapshotScheduler");

    await runSnapshotJobNow();

    expect(pyClientPost).toHaveBeenCalledWith("/daily-snapshot/capture", { role: "md", triggered_by: "scheduler" });
    expect(pyClientPost).toHaveBeenCalledWith("/learning/evidence/capture-recommendations", {
      role: "md",
      triggered_by: "scheduler",
    });
    expect(getSnapshotSchedulerStatus().status.lastResult).toBe("success");
  });

  it("a recommendation-evidence failure never marks the snapshot job itself as failed", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/daily-snapshot/capture") return { snapshot_date: "2026-09-07" };
      throw new Error("learning capture down");
    });
    const { runSnapshotJobNow, getSnapshotSchedulerStatus } = await import("../src/services/snapshotScheduler");

    await runSnapshotJobNow();

    expect(getSnapshotSchedulerStatus().status.lastResult).toBe("success");
  });

  it("still attempts recommendation-evidence capture even when the snapshot capture itself fails", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/daily-snapshot/capture") throw new Error("snapshot capture down");
      return { ok: true };
    });
    const { runSnapshotJobNow, getSnapshotSchedulerStatus } = await import("../src/services/snapshotScheduler");

    await runSnapshotJobNow();

    expect(pyClientPost).toHaveBeenCalledWith("/learning/evidence/capture-recommendations", {
      role: "md",
      triggered_by: "scheduler",
    });
    expect(getSnapshotSchedulerStatus().status.lastResult).toBe("error");
  });

  // Phase 26, Part 7 — a small, additive learning-capture-specific status
  // tracker. No new cron job; this only records what captureRecommendationEvidence
  // already does inside the existing daily tick.
  it("records a successful learning capture with the real returned record count", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/daily-snapshot/capture") return { snapshot_date: "2026-09-07" };
      return { recommendations_observed: 3, total_recommendation_evidence: 11 };
    });
    const { runSnapshotJobNow, getLearningCaptureStatus } = await import("../src/services/snapshotScheduler");

    await runSnapshotJobNow();

    const captured = getLearningCaptureStatus();
    expect(captured.status.lastResult).toBe("success");
    expect(captured.status.lastRecordCount).toBe(11);
    expect(captured.status.captureActive).toBe(true);
  });

  it("records a failed learning capture and never claims capture is active before any success", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/daily-snapshot/capture") return { snapshot_date: "2026-09-07" };
      throw new Error("learning capture down");
    });
    const { runSnapshotJobNow, getLearningCaptureStatus } = await import("../src/services/snapshotScheduler");

    await runSnapshotJobNow();

    const captured = getLearningCaptureStatus();
    expect(captured.status.lastResult).toBe("error");
    expect(captured.status.lastError).toBe("learning capture down");
    expect(captured.status.captureActive).toBe(false);
  });

  it("a learning-capture failure never affects the snapshot job's own success status (unchanged Phase 23 guarantee)", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/daily-snapshot/capture") return { snapshot_date: "2026-09-07" };
      throw new Error("learning capture down");
    });
    const { runSnapshotJobNow, getSnapshotSchedulerStatus, getLearningCaptureStatus } = await import(
      "../src/services/snapshotScheduler"
    );

    await runSnapshotJobNow();

    expect(getSnapshotSchedulerStatus().status.lastResult).toBe("success");
    expect(getLearningCaptureStatus().status.lastResult).toBe("error");
  });

  // Phase 64 — per-automation enable/disable, overlap protection, run history.
  it("skips BOTH the snapshot capture and the dependent learning-evidence capture when disabled via Automation Center", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: { snapshot: { enabled: false } } };
      throw new Error(`unexpected post to ${path}`);
    });
    const { runSnapshotJobNow, getSnapshotSchedulerStatus } = await import("../src/services/snapshotScheduler");

    await runSnapshotJobNow();

    const { status } = getSnapshotSchedulerStatus();
    expect(status.lastResult).toBe("skipped");
    expect(status.lastReason).toBe("disabled");
    expect(pyClientPost).not.toHaveBeenCalledWith("/daily-snapshot/capture", expect.anything());
    expect(pyClientPost).not.toHaveBeenCalledWith("/learning/evidence/capture-recommendations", expect.anything());
  });

  it("a second overlapping run is skipped while the first is still in flight", async () => {
    let resolveFirst!: (v: unknown) => void;
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      if (path === "/daily-snapshot/capture") return new Promise((resolve) => (resolveFirst = resolve));
      return Promise.resolve({ recommendations_observed: 0, total_recommendation_evidence: 0 });
    });
    const { runSnapshotJobNow, getSnapshotSchedulerStatus } = await import("../src/services/snapshotScheduler");

    const firstRun = runSnapshotJobNow();
    while (!resolveFirst) await new Promise((r) => setTimeout(r, 0));
    const secondRun = runSnapshotJobNow();
    resolveFirst({ snapshot_date: "2026-09-07" });
    await Promise.all([firstRun, secondRun]);

    const captureCalls = pyClientPost.mock.calls.filter((c) => c[0] === "/daily-snapshot/capture");
    expect(captureCalls).toHaveLength(1);
    expect(getSnapshotSchedulerStatus().status.lastResult).toBe("success");
  });

  it("run history accumulates, newest first", async () => {
    pyClientPost.mockResolvedValue({ snapshot_date: "2026-09-07" });
    const { runSnapshotJobNow, getSnapshotSchedulerStatus } = await import("../src/services/snapshotScheduler");

    await runSnapshotJobNow();
    await runSnapshotJobNow();

    const { status } = getSnapshotSchedulerStatus();
    expect(status.history.length).toBeGreaterThanOrEqual(2);
    expect(status.history[0].result).toBe("success");
  });

  // MASTER TASK v4 — generalized startup catch-up, 2026-11-11: node-cron
  // missed every tick for hours that day, including this job's own 7am
  // run. captureDailySnapshot() is a real upsert by date, so a late or
  // repeated call is always safe.
  it("runs a catch-up on startup when 7am has already passed today", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 10, 11, 14, 10)); // Wed Nov 11 2026, 2:10 PM
    const scheduleMock = vi.fn();
    vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
    pyClientPost.mockResolvedValue({ snapshot_date: "2026-11-11" });
    const { startSnapshotScheduler, getSnapshotSchedulerStatus } = await import("../src/services/snapshotScheduler");

    startSnapshotScheduler();
    await vi.advanceTimersByTimeAsync(50);

    expect(pyClientPost).toHaveBeenCalledWith("/daily-snapshot/capture", { role: "md", triggered_by: "scheduler" });
    expect(getSnapshotSchedulerStatus().status.lastResult).toBe("success");
  });

  it("does NOT run a catch-up on startup before 7am", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 10, 11, 6, 0)); // Wed Nov 11 2026, 6:00 AM
    const scheduleMock = vi.fn();
    vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
    const { startSnapshotScheduler, getSnapshotSchedulerStatus } = await import("../src/services/snapshotScheduler");

    startSnapshotScheduler();
    await vi.advanceTimersByTimeAsync(50);

    expect(pyClientPost).not.toHaveBeenCalledWith("/daily-snapshot/capture", expect.anything());
    expect(getSnapshotSchedulerStatus().status.lastRun).toBeNull();
  });
});

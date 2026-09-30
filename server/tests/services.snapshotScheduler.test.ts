import { beforeEach, describe, expect, it, vi } from "vitest";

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
});

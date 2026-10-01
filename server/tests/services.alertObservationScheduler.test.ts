import { beforeEach, describe, expect, it, vi } from "vitest";

// Phase 9/61 — Alert Observation scheduler. No dedicated unit test file
// existed for this scheduler's own run-function logic before Phase 64
// (only indirectly exercised via the Python-side alert-lifecycle tests
// and the Express route exposing its status) — this file covers both
// that pre-existing gap's baseline behavior and this phase's own new
// additions (enable/disable, overlap protection, run history), via
// runObservationJobNow() directly (never startAlertObservationScheduler(),
// which would register a real cron timer). No real email is sent — only
// a mocked FastAPI call.

const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: vi.fn() },
}));

describe("alertObservationScheduler", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
    vi.doUnmock("node-cron");
  });

  it("records a successful observation with the real summary", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: {} };
      if (path === "/agent-core/alert-lifecycle/observe") {
        return { new: ["a1"], reactivated: [], resolved: [], total_active: 3, total_observed: 10, critical_notification_sent: false };
      }
      throw new Error(`unexpected post to ${path}`);
    });
    const { runObservationJobNow, getAlertObservationSchedulerStatus } = await import("../src/services/alertObservationScheduler");

    await runObservationJobNow();

    const { status } = getAlertObservationSchedulerStatus();
    expect(status.lastResult).toBe("success");
    expect(status.lastSummary?.total_active).toBe(3);
  });

  it("records a failure as 'error' without throwing", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: {} };
      throw new Error("FastAPI unreachable");
    });
    const { runObservationJobNow, getAlertObservationSchedulerStatus } = await import("../src/services/alertObservationScheduler");

    await expect(runObservationJobNow()).resolves.toBeUndefined();
    const { status } = getAlertObservationSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("FastAPI unreachable");
  });

  it("startAlertObservationScheduler only registers a cron job once, even if called twice", async () => {
    const scheduleMock = vi.fn();
    vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
    const { startAlertObservationScheduler } = await import("../src/services/alertObservationScheduler");

    startAlertObservationScheduler();
    startAlertObservationScheduler();

    expect(scheduleMock).toHaveBeenCalledTimes(1);
  });

  // Phase 64 — per-automation enable/disable, overlap protection, run history.
  it("skips the real observation entirely when disabled via Automation Center", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: { alertObservation: { enabled: false } } };
      throw new Error(`unexpected post to ${path}`); // the real observe endpoint must never be reached
    });
    const { runObservationJobNow, getAlertObservationSchedulerStatus } = await import("../src/services/alertObservationScheduler");

    await runObservationJobNow();

    const { status } = getAlertObservationSchedulerStatus();
    expect(status.lastResult).toBe("skipped");
    expect(status.lastReason).toBe("disabled");
  });

  it("a second overlapping run is skipped while the first is still in flight", async () => {
    let resolveFirst!: (v: unknown) => void;
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      return new Promise((resolve) => (resolveFirst = resolve));
    });
    const { runObservationJobNow, getAlertObservationSchedulerStatus } = await import("../src/services/alertObservationScheduler");

    const firstRun = runObservationJobNow();
    while (!resolveFirst) await new Promise((r) => setTimeout(r, 0));
    const secondRun = runObservationJobNow();
    resolveFirst({ new: [], reactivated: [], resolved: [], total_active: 0, total_observed: 0, critical_notification_sent: false });
    await Promise.all([firstRun, secondRun]);

    const observeCalls = pyClientPost.mock.calls.filter((c) => c[0] === "/agent-core/alert-lifecycle/observe");
    expect(observeCalls).toHaveLength(1);
  });

  it("run history accumulates, newest first", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: {} };
      return { new: [], reactivated: [], resolved: [], total_active: 1, total_observed: 1, critical_notification_sent: false };
    });
    const { runObservationJobNow, getAlertObservationSchedulerStatus } = await import("../src/services/alertObservationScheduler");

    await runObservationJobNow();
    await runObservationJobNow();

    const { status } = getAlertObservationSchedulerStatus();
    expect(status.history.length).toBeGreaterThanOrEqual(2);
    expect(status.history[0].result).toBe("success");
  });
});

import { beforeEach, describe, expect, it, vi } from "vitest";

// Phase 13, Track C — Priority A test #7. Exercises the Phase 10.1
// Kill-Switch gate via runJobNow() directly — never calls startScheduler()
// (which would register real cron jobs on real timers). pyClient is fully
// mocked; no real email is ever sent by this test file.

const pyClientPost = vi.fn();
const pyClientGet = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: pyClientGet },
}));

beforeEach(() => {
  vi.clearAllMocks();
  vi.resetModules();
  process.env.ALERT_TO_EMAIL = "md@example.com";
  delete process.env.REPORT_EMAIL_TO;
});

describe("scheduler Kill Switch gate (runJobNow)", () => {
  it("skips the job and never sends when the Kill Switch is active", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/kill-switch") return { active: true };
      throw new Error(`unexpected post to ${path}`);
    });
    const { runJobNow, getSchedulerStatus } = await import("../src/services/scheduler");

    const ran = await runJobNow("dailyAlertCheck");
    expect(ran).toBe(true);
    expect(pyClientPost).toHaveBeenCalledWith("/agent-core/operations/kill-switch", { role: "md" });
    expect(pyClientPost).not.toHaveBeenCalledWith("/notifications/send-email", expect.anything());
    expect(getSchedulerStatus().status.dailyAlertCheck.lastResult).toBe("skipped");
  });

  it("runs the job normally when the Kill Switch is inactive", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/kill-switch") return { active: false };
      if (path === "/notifications/send-email") return { success: true };
      throw new Error(`unexpected post to ${path}`);
    });
    pyClientGet.mockResolvedValue({ critical_count: 2, high_count: 1, groups: { a: [{ priority: "HIGH", message: "test" }] } });
    const { runJobNow, getSchedulerStatus } = await import("../src/services/scheduler");

    await runJobNow("dailyAlertCheck");
    expect(pyClientPost).toHaveBeenCalledWith(
      "/notifications/send-email",
      expect.objectContaining({ to_emails: ["md@example.com"] })
    );
    expect(getSchedulerStatus().status.dailyAlertCheck.lastResult).toBe("success");
  });

  it("does not send when there are zero critical/high alerts, even with the Kill Switch inactive", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/kill-switch") return { active: false };
      throw new Error(`unexpected post to ${path}`);
    });
    pyClientGet.mockResolvedValue({ critical_count: 0, high_count: 0, groups: {} });
    const { runJobNow, getSchedulerStatus } = await import("../src/services/scheduler");

    await runJobNow("dailyAlertCheck");
    expect(pyClientPost).not.toHaveBeenCalledWith("/notifications/send-email", expect.anything());
    expect(getSchedulerStatus().status.dailyAlertCheck.lastResult).toBe("success");
  });

  it("fails open (still runs the job) if the Kill Switch status check itself errors", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/kill-switch") throw new Error("FastAPI unreachable");
      if (path === "/notifications/send-email") return { success: true };
      throw new Error(`unexpected post to ${path}`);
    });
    pyClientGet.mockResolvedValue({ critical_count: 1, high_count: 0, groups: {} });
    const { runJobNow, getSchedulerStatus } = await import("../src/services/scheduler");

    await runJobNow("dailyAlertCheck");
    expect(pyClientPost).toHaveBeenCalledWith("/notifications/send-email", expect.anything());
    expect(getSchedulerStatus().status.dailyAlertCheck.lastResult).toBe("success");
  });

  it("returns false for an unknown job name without throwing", async () => {
    const { runJobNow } = await import("../src/services/scheduler");
    const ran = await runJobNow("not_a_real_job");
    expect(ran).toBe(false);
  });

  // Phase 64 — per-automation enable/disable, overlap protection, run history.
  it("skips a disabled job (checked before the Kill Switch), never sending", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: { "core.dailyAlertCheck": { enabled: false } } };
      throw new Error(`unexpected post to ${path}`); // kill-switch/send must never be reached
    });
    const { runJobNow, getSchedulerStatus } = await import("../src/services/scheduler");

    await runJobNow("dailyAlertCheck");
    expect(getSchedulerStatus().status.dailyAlertCheck.lastResult).toBe("skipped");
    expect(getSchedulerStatus().status.dailyAlertCheck.lastReason).toBe("disabled via Automation Center");
  });

  it("disabling one job never affects another job's own enabled state", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: { "core.dailyAlertCheck": { enabled: false }, "core.eveningSummary": { enabled: true } } };
      if (path === "/agent-core/operations/kill-switch") return { active: false };
      throw new Error(`unexpected post to ${path}`);
    });
    pyClientGet.mockResolvedValue({ critical_count: 0, high_count: 0, groups: {} });
    const { runJobNow, getSchedulerStatus } = await import("../src/services/scheduler");

    await runJobNow("dailyAlertCheck");
    await runJobNow("eveningSummary");

    expect(getSchedulerStatus().status.dailyAlertCheck.lastResult).toBe("skipped");
    expect(getSchedulerStatus().status.eveningSummary.lastResult).not.toBe("skipped");
  });

  it("a second overlapping run of the SAME job is skipped; a different job is unaffected", async () => {
    const pendingKillSwitchResolvers: Array<(v: unknown) => void> = [];
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      if (path === "/agent-core/operations/kill-switch") return new Promise((resolve) => pendingKillSwitchResolvers.push(resolve));
      return Promise.resolve({ success: true });
    });
    pyClientGet.mockResolvedValue({ critical_count: 0, high_count: 0, groups: {} });
    const { runJobNow, getSchedulerStatus } = await import("../src/services/scheduler");

    const firstRun = runJobNow("dailyAlertCheck");
    while (pendingKillSwitchResolvers.length < 1) await new Promise((r) => setTimeout(r, 0));
    const secondRun = runJobNow("dailyAlertCheck"); // same job, overlapping — must be skipped, never reaches kill-switch
    const thirdRun = runJobNow("autoStockReport"); // different job — must proceed independently, reaches its own kill-switch call
    while (pendingKillSwitchResolvers.length < 2) await new Promise((r) => setTimeout(r, 0));
    pendingKillSwitchResolvers.forEach((resolve) => resolve({ active: false }));
    await Promise.all([firstRun, secondRun, thirdRun]);

    const killSwitchCalls = pyClientPost.mock.calls.filter((c) => c[0] === "/agent-core/operations/kill-switch");
    expect(killSwitchCalls).toHaveLength(2); // one for dailyAlertCheck, one for autoStockReport — never a 3rd for the overlapping call
    expect(getSchedulerStatus().status.dailyAlertCheck.lastResult).not.toBe(null);
    expect(getSchedulerStatus().status.autoStockReport.lastResult).not.toBe(null);
  });

  it("run history accumulates per job, newest first", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: {} };
      if (path === "/agent-core/operations/kill-switch") return { active: false };
      return { success: true };
    });
    pyClientGet.mockResolvedValue({ critical_count: 0, high_count: 0, groups: {} });
    const { runJobNow, getSchedulerStatus } = await import("../src/services/scheduler");

    await runJobNow("dailyAlertCheck");
    await runJobNow("dailyAlertCheck");

    const { history } = getSchedulerStatus().status.dailyAlertCheck;
    expect(history.length).toBeGreaterThanOrEqual(2);
    expect(history[0].result).toBe("success");
  });
});

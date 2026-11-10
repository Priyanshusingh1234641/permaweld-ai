import { beforeEach, describe, expect, it, vi } from "vitest";

// MASTER TASK v4, Phase 4 — Tender Parser deadline reminders, run from
// the EXISTING app scheduler. Same test shape as
// services.collectionFollowupScheduler.test.ts. No real customer
// message is ever sent — pyClient is mocked, and the sweep itself only
// ever produces internal (in-app) notifications.

const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: vi.fn() },
}));

describe("tenderDeadlineReminderScheduler", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
    vi.doUnmock("node-cron");
  });

  it("calls the real reminder-sweep endpoint and records success with real counts", async () => {
    pyClientPost.mockResolvedValue({ status: "completed", notifications_sent: ["TDR_1", "TDR_2"] });
    const { runTenderDeadlineReminderSweepNow, getTenderDeadlineReminderSchedulerStatus } = await import(
      "../src/services/tenderDeadlineReminderScheduler"
    );

    await runTenderDeadlineReminderSweepNow();

    expect(pyClientPost).toHaveBeenCalledWith("/tender/deadlines/run-reminder-sweep", {});
    const { status } = getTenderDeadlineReminderSchedulerStatus();
    expect(status.lastResult).toBe("completed");
    expect(status.lastNotificationsSentCount).toBe(2);
  });

  it("records a network/HTTP failure as 'error' without throwing", async () => {
    pyClientPost.mockRejectedValue(new Error("FastAPI unreachable"));
    const { runTenderDeadlineReminderSweepNow, getTenderDeadlineReminderSchedulerStatus } = await import(
      "../src/services/tenderDeadlineReminderScheduler"
    );

    await expect(runTenderDeadlineReminderSweepNow()).resolves.toBeUndefined();
    const { status } = getTenderDeadlineReminderSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("FastAPI unreachable");
  });

  it("startTenderDeadlineReminderScheduler only registers a cron job once, even if called twice", async () => {
    const scheduleMock = vi.fn();
    vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
    const { startTenderDeadlineReminderScheduler } = await import("../src/services/tenderDeadlineReminderScheduler");

    startTenderDeadlineReminderScheduler();
    startTenderDeadlineReminderScheduler();
    startTenderDeadlineReminderScheduler();

    expect(scheduleMock).toHaveBeenCalledTimes(1);
  });

  it("runs once daily at 9:15am", async () => {
    const { getTenderDeadlineReminderSchedulerStatus } = await import("../src/services/tenderDeadlineReminderScheduler");
    expect(getTenderDeadlineReminderSchedulerStatus().schedule).toBe("15 9 * * *");
  });

  it("keeps a bounded run history across repeated manual runs", async () => {
    pyClientPost.mockResolvedValue({ status: "completed", notifications_sent: [] });
    const { runTenderDeadlineReminderSweepNow, getTenderDeadlineReminderSchedulerStatus } = await import(
      "../src/services/tenderDeadlineReminderScheduler"
    );

    for (let i = 0; i < 15; i++) {
      await runTenderDeadlineReminderSweepNow();
    }

    const { status } = getTenderDeadlineReminderSchedulerStatus();
    expect(status.history.length).toBeLessThanOrEqual(10);
  });
});

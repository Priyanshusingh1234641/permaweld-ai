import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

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
    vi.useRealTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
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

  // MASTER TASK v4 — generalized startup catch-up, 2026-11-11: node-cron
  // missed every tick for hours that day, including this job's own
  // 9:15am run. The real sweep is deduped per draft/deadline-type/day,
  // so a late or repeated call is always safe.
  it("runs a catch-up on startup when 9:15am has already passed today", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 10, 11, 14, 10)); // Wed Nov 11 2026, 2:10 PM
    const scheduleMock = vi.fn();
    vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
    pyClientPost.mockResolvedValue({ status: "completed", notifications_sent: [] });
    const { startTenderDeadlineReminderScheduler, getTenderDeadlineReminderSchedulerStatus } = await import(
      "../src/services/tenderDeadlineReminderScheduler"
    );

    startTenderDeadlineReminderScheduler();
    await vi.advanceTimersByTimeAsync(50);

    expect(pyClientPost).toHaveBeenCalledWith("/tender/deadlines/run-reminder-sweep", {});
    expect(getTenderDeadlineReminderSchedulerStatus().status.lastResult).toBe("completed");
  });

  it("does NOT run a catch-up on startup before 9:15am", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 10, 11, 9, 0)); // Wed Nov 11 2026, 9:00 AM
    const scheduleMock = vi.fn();
    vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
    const { startTenderDeadlineReminderScheduler, getTenderDeadlineReminderSchedulerStatus } = await import(
      "../src/services/tenderDeadlineReminderScheduler"
    );

    startTenderDeadlineReminderScheduler();
    await vi.advanceTimersByTimeAsync(50);

    expect(pyClientPost).not.toHaveBeenCalled();
    expect(getTenderDeadlineReminderSchedulerStatus().status.lastRun).toBeNull();
  });
});

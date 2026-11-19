import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const pyClientPost = vi.fn();
const pyClientGet = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  // Fix, 2026-11-19 — the startup catch-up now calls waitForFastApiHealthy()
  // (GET /health) before the real fetch job; `get` must resolve by
  // default so these tests exercise the real catch-up body, not an
  // infinite real-time poll.
  pyClient: { post: pyClientPost, get: pyClientGet },
}));

// MASTER TASK v4, Phase 0 — read-only mailbox fetch for the stock
// manager's daily Excel report, run from the EXISTING app scheduler.
// Same test shape as services.businessReportDigestScheduler.test.ts.

describe("stockManagerEmailFetchScheduler", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
    vi.doUnmock("node-cron");
    vi.useRealTimers();
    pyClientGet.mockResolvedValue({ status: "ok" }); // GET /health — default healthy, per-test override where needed
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("calls the email-fetch endpoint with role=md and records success", async () => {
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      return Promise.resolve({ status: "OK", todays_report_received: true });
    });
    const { runStockManagerEmailFetchJobNow, getStockManagerEmailFetchSchedulerStatus } = await import(
      "../src/services/stockManagerEmailFetchScheduler"
    );

    await runStockManagerEmailFetchJobNow();

    expect(pyClientPost).toHaveBeenCalledWith("/stock-manager-reports/email-fetch?role=md", {});
    const { status } = getStockManagerEmailFetchSchedulerStatus();
    expect(status.lastResult).toBe("success");
    expect(status.lastTodaysReportReceived).toBe(true);
  });

  it("is skipped when disabled via the Automation Center", async () => {
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: { stockManagerEmailFetch: { enabled: false } } });
      throw new Error("should not reach email-fetch");
    });
    const { runStockManagerEmailFetchJobNow, getStockManagerEmailFetchSchedulerStatus } = await import(
      "../src/services/stockManagerEmailFetchScheduler"
    );

    await runStockManagerEmailFetchJobNow();

    expect(getStockManagerEmailFetchSchedulerStatus().status.lastResult).toBe("skipped");
    expect(getStockManagerEmailFetchSchedulerStatus().status.lastReason).toBe("disabled");
  });

  it("records a 'skipped' (not success/error) result when EMAIL_INGEST_ENABLED is false in .env", async () => {
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      return Promise.resolve({ status: "disabled", reason: "EMAIL_INGEST_ENABLED is not 'true'" });
    });
    const { runStockManagerEmailFetchJobNow, getStockManagerEmailFetchSchedulerStatus } = await import(
      "../src/services/stockManagerEmailFetchScheduler"
    );

    await runStockManagerEmailFetchJobNow();

    const { status } = getStockManagerEmailFetchSchedulerStatus();
    expect(status.lastResult).toBe("skipped");
    expect(status.lastReason).toBe("EMAIL_INGEST_ENABLED is not true");
  });

  it("records a real FastAPI-reported error distinctly, never masked as success", async () => {
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      return Promise.resolve({ status: "error", reason: "could not connect: [Errno 111] Connection refused" });
    });
    const { runStockManagerEmailFetchJobNow, getStockManagerEmailFetchSchedulerStatus } = await import(
      "../src/services/stockManagerEmailFetchScheduler"
    );

    await runStockManagerEmailFetchJobNow();

    const { status } = getStockManagerEmailFetchSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("could not connect: [Errno 111] Connection refused");
  });

  it("records a network/throw failure in its own isolated status, never throwing", async () => {
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      return Promise.reject(new Error("fastapi down"));
    });
    const { runStockManagerEmailFetchJobNow, getStockManagerEmailFetchSchedulerStatus } = await import(
      "../src/services/stockManagerEmailFetchScheduler"
    );

    await runStockManagerEmailFetchJobNow();

    const { status } = getStockManagerEmailFetchSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("fastapi down");
  });

  it("runs Monday through Saturday at 10:30, with a 12:30 retry, never Sunday", async () => {
    const { getStockManagerEmailFetchSchedulerStatus } = await import("../src/services/stockManagerEmailFetchScheduler");
    const status = getStockManagerEmailFetchSchedulerStatus();
    expect(status.mainSchedule).toBe("30 10 * * 1-6");
    expect(status.retrySchedule).toBe("30 12 * * 1-6");
  });

  it("keeps a bounded run history across repeated manual runs", async () => {
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      return Promise.resolve({ status: "OK", todays_report_received: false });
    });
    const { runStockManagerEmailFetchJobNow, getStockManagerEmailFetchSchedulerStatus } = await import(
      "../src/services/stockManagerEmailFetchScheduler"
    );

    for (let i = 0; i < 15; i++) {
      await runStockManagerEmailFetchJobNow();
    }

    const { status } = getStockManagerEmailFetchSchedulerStatus();
    expect(status.history.length).toBeLessThanOrEqual(10);
  });

  // MASTER TASK v4 — real-world finding, 2026-11-11: node-cron missed
  // every tick that day, including this job's own 10:30/12:30 slots, and
  // never catches up a missed tick on its own. startStockManagerEmailFetchScheduler()
  // now runs one safe, idempotent catch-up check at startup instead of
  // silently waiting until tomorrow's tick.
  it("runs a catch-up fetch on startup when today's main time has already passed, on an allowed weekday", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 10, 11, 14, 10)); // Wed Nov 11 2026, 2:10 PM — well past 10:30
    const scheduleMock = vi.fn();
    vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      return Promise.resolve({ status: "OK", todays_report_received: true });
    });
    const { startStockManagerEmailFetchScheduler, getStockManagerEmailFetchSchedulerStatus } = await import(
      "../src/services/stockManagerEmailFetchScheduler"
    );

    startStockManagerEmailFetchScheduler();
    await vi.advanceTimersByTimeAsync(50); // drains the fire-and-forget catch-up run's already-resolved mock promises

    expect(pyClientPost).toHaveBeenCalledWith("/stock-manager-reports/email-fetch?role=md", {});
    const { status } = getStockManagerEmailFetchSchedulerStatus();
    expect(status.lastResult).toBe("success");
    expect(status.history[0].trigger).toBe("catchup");
  });

  // Fix, 2026-11-19 — the original motivating finding (real log evidence,
  // week of 2026-11-13..19): every startup catch-up failed with
  // "connect ECONNREFUSED 127.0.0.1:8000" because FastAPI was not yet
  // listening. The catch-up must now wait for GET /health to succeed
  // before attempting the real fetch, rather than racing it.
  it("waits for GET /health to succeed before attempting the catch-up fetch, never racing FastAPI's boot", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 10, 11, 14, 10)); // Wed Nov 11 2026, 2:10 PM — well past 10:30
    const scheduleMock = vi.fn();
    vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));

    // FastAPI refuses the first 2 health checks (still booting), then
    // comes up — the real-world ECONNREFUSED-then-ready sequence.
    pyClientGet
      .mockRejectedValueOnce(new Error("connect ECONNREFUSED 127.0.0.1:8000"))
      .mockRejectedValueOnce(new Error("connect ECONNREFUSED 127.0.0.1:8000"))
      .mockResolvedValueOnce({ status: "ok" });
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      return Promise.resolve({ status: "OK", todays_report_received: true });
    });
    const { startStockManagerEmailFetchScheduler, getStockManagerEmailFetchSchedulerStatus } = await import(
      "../src/services/stockManagerEmailFetchScheduler"
    );

    startStockManagerEmailFetchScheduler();
    // The real fetch must not have been attempted yet — still waiting on /health.
    await vi.advanceTimersByTimeAsync(10);
    expect(pyClientPost).not.toHaveBeenCalledWith("/stock-manager-reports/email-fetch?role=md", {});

    // Advance past the 2s poll interval twice (health check retries), then let the real fetch run.
    await vi.advanceTimersByTimeAsync(5000);

    expect(pyClientGet).toHaveBeenCalledWith("/health");
    expect(pyClientGet).toHaveBeenCalledTimes(3);
    expect(pyClientPost).toHaveBeenCalledWith("/stock-manager-reports/email-fetch?role=md", {});
    const { status } = getStockManagerEmailFetchSchedulerStatus();
    expect(status.lastResult).toBe("success");
  });

  it("does NOT run a catch-up fetch on startup when today's main time has not yet passed", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 10, 11, 9, 0)); // Wed Nov 11 2026, 9:00 AM — before 10:30
    const scheduleMock = vi.fn();
    vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
    const { startStockManagerEmailFetchScheduler, getStockManagerEmailFetchSchedulerStatus } = await import(
      "../src/services/stockManagerEmailFetchScheduler"
    );

    startStockManagerEmailFetchScheduler();
    await vi.advanceTimersByTimeAsync(50);

    expect(pyClientPost).not.toHaveBeenCalled();
    expect(getStockManagerEmailFetchSchedulerStatus().status.lastRun).toBeNull();
  });

  it("does NOT run a catch-up fetch on startup on a Sunday, even well past the time", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date(2026, 10, 15, 14, 10)); // Sun Nov 15 2026
    const scheduleMock = vi.fn();
    vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
    const { startStockManagerEmailFetchScheduler, getStockManagerEmailFetchSchedulerStatus } = await import(
      "../src/services/stockManagerEmailFetchScheduler"
    );

    startStockManagerEmailFetchScheduler();
    await vi.advanceTimersByTimeAsync(50);

    expect(pyClientPost).not.toHaveBeenCalled();
    expect(getStockManagerEmailFetchSchedulerStatus().status.lastRun).toBeNull();
  });
});

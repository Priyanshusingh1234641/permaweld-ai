import { beforeEach, describe, expect, it, vi } from "vitest";

const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost },
}));

// MASTER TASK v4, Phase 0 — read-only mailbox fetch for the stock
// manager's daily Excel report, run from the EXISTING app scheduler.
// Same test shape as services.businessReportDigestScheduler.test.ts.

describe("stockManagerEmailFetchScheduler", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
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
});

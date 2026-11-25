import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Owner request, 2026-11-25 — agent_core.tally_history.master_sync.
// run_stock_and_outstanding_sync() was never scheduled anywhere before
// this (confirmed by search: only a test and a one-off manual script
// run ever called it), which is why the stock master snapshot was stuck
// 16 days stale. This scheduler uses the EXACT SAME background-job +
// cross-process-lock pattern as tallyIngestionScheduler.ts (see that
// file's own test for the shared-lock behavior itself, covered at the
// Python layer in tests/test_sync_run_status.py) — tests here only
// cover this scheduler's OWN status/history bookkeeping.

const pyClientPost = vi.fn();
const pyClientGet = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: pyClientGet },
}));

function mockSyncCompletesWith(result: Record<string, unknown>) {
  pyClientPost.mockImplementation((path: string) => {
    if (path === "/tally-connect/stock-master-sync/background") return Promise.resolve({ status: "started" });
    throw new Error(`unexpected post to ${path}`);
  });
  pyClientGet.mockImplementation((path: string) => {
    if (path === "/health") return Promise.resolve({ status: "ok" });
    if (path === "/tally-connect/sync-status") {
      return Promise.resolve({ stock_master_sync: { status: "success", result } });
    }
    throw new Error(`unexpected get to ${path}`);
  });
}

describe("stockMasterSyncScheduler", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
    vi.doUnmock("node-cron");
    vi.useRealTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("records a successful run with real returned statistics", async () => {
    mockSyncCompletesWith({ status: "OK", records_fetched: 278, records_added: 278, duplicates_skipped: 0, errors: [] });
    const { runStockMasterSyncJobNow, getStockMasterSyncSchedulerStatus } = await import(
      "../src/services/stockMasterSyncScheduler"
    );

    await runStockMasterSyncJobNow();

    expect(pyClientPost).toHaveBeenCalledWith("/tally-connect/stock-master-sync/background", {});
    expect(pyClientGet).toHaveBeenCalledWith("/tally-connect/sync-status");
    const { status } = getStockMasterSyncSchedulerStatus();
    expect(status.lastResult).toBe("success");
    expect(status.recordsAdded).toBe(278);
    expect(status.lastSuccess).not.toBeNull();
  });

  it("records TALLY_UNAVAILABLE as an error, never a fabricated success", async () => {
    mockSyncCompletesWith({ status: "TALLY_UNAVAILABLE", records_fetched: 0, records_added: 0, duplicates_skipped: 0, errors: ["Tally HTTP server is not reachable."] });
    const { runStockMasterSyncJobNow, getStockMasterSyncSchedulerStatus } = await import(
      "../src/services/stockMasterSyncScheduler"
    );

    await runStockMasterSyncJobNow();

    const { status } = getStockMasterSyncSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("Tally HTTP server is not reachable.");
  });

  it("records COMPANY_MISMATCH as an error with the real message", async () => {
    mockSyncCompletesWith({
      status: "COMPANY_MISMATCH", records_fetched: 0, records_added: 0, duplicates_skipped: 0,
      errors: ["Tally: wrong company open"],
    });
    const { runStockMasterSyncJobNow, getStockMasterSyncSchedulerStatus } = await import(
      "../src/services/stockMasterSyncScheduler"
    );

    await runStockMasterSyncJobNow();

    const { status } = getStockMasterSyncSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("Tally: wrong company open");
  });

  it("records a network/HTTP failure as 'error' without throwing", async () => {
    pyClientPost.mockRejectedValue(new Error("FastAPI unreachable"));
    const { runStockMasterSyncJobNow, getStockMasterSyncSchedulerStatus } = await import(
      "../src/services/stockMasterSyncScheduler"
    );

    await expect(runStockMasterSyncJobNow()).resolves.toBeUndefined();

    const { status } = getStockMasterSyncSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("FastAPI unreachable");
  });

  it("records the background job's own reported error", async () => {
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/tally-connect/stock-master-sync/background") return Promise.resolve({ status: "started" });
      throw new Error(`unexpected post to ${path}`);
    });
    pyClientGet.mockImplementation((path: string) => {
      if (path === "/tally-connect/sync-status") {
        return Promise.resolve({ stock_master_sync: { status: "error", error: "RuntimeError: Tally connection reset" } });
      }
      throw new Error(`unexpected get to ${path}`);
    });
    const { runStockMasterSyncJobNow, getStockMasterSyncSchedulerStatus } = await import("../src/services/stockMasterSyncScheduler");

    await runStockMasterSyncJobNow();

    const { status } = getStockMasterSyncSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("RuntimeError: Tally connection reset");
  });

  it("skips entirely when disabled via Automation Center", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: { stockMasterSync: { enabled: false } } };
      throw new Error(`unexpected post to ${path}`);
    });
    const { runStockMasterSyncJobNow, getStockMasterSyncSchedulerStatus } = await import("../src/services/stockMasterSyncScheduler");

    await runStockMasterSyncJobNow();

    const { status } = getStockMasterSyncSchedulerStatus();
    expect(status.lastResult).toBe("skipped");
    expect(status.lastReason).toBe("disabled");
  });

  it("is skipped (never polls) while the Python-side lock reports already_running — e.g. a Tally ingestion is in progress", async () => {
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/tally-connect/stock-master-sync/background") {
        return Promise.resolve({ status: "already_running", started_at: "2026-11-25T05:30:00+00:00" });
      }
      throw new Error(`unexpected post to ${path}`);
    });
    const { runStockMasterSyncJobNow, getStockMasterSyncSchedulerStatus } = await import("../src/services/stockMasterSyncScheduler");

    await runStockMasterSyncJobNow();

    expect(pyClientGet).not.toHaveBeenCalled();
    const { status } = getStockMasterSyncSchedulerStatus();
    expect(status.lastResult).toBe("skipped");
    expect(status.lastReason).toContain("already running");
  });

  it("a second overlapping Node-side invocation is skipped while the first is still polling", async () => {
    let resolveStatusPoll!: (v: unknown) => void;
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      if (path === "/tally-connect/stock-master-sync/background") return Promise.resolve({ status: "started" });
      throw new Error(`unexpected post to ${path}`);
    });
    pyClientGet.mockImplementation((path: string) => {
      if (path === "/tally-connect/sync-status") return new Promise((resolve) => (resolveStatusPoll = resolve));
      throw new Error(`unexpected get to ${path}`);
    });
    const { runStockMasterSyncJobNow, getStockMasterSyncSchedulerStatus } = await import("../src/services/stockMasterSyncScheduler");

    const firstRun = runStockMasterSyncJobNow();
    while (!resolveStatusPoll) await new Promise((r) => setTimeout(r, 0));
    const secondRun = runStockMasterSyncJobNow();
    resolveStatusPoll({ stock_master_sync: { status: "success", result: { status: "OK", records_fetched: 278, records_added: 278, duplicates_skipped: 0, errors: [] } } });
    await Promise.all([firstRun, secondRun]);

    const startCalls = pyClientPost.mock.calls.filter((c) => c[0] === "/tally-connect/stock-master-sync/background");
    expect(startCalls).toHaveLength(1);
    const { status } = getStockMasterSyncSchedulerStatus();
    expect(status.lastResult).toBe("success");
  });

  it("run history accumulates, newest first", async () => {
    mockSyncCompletesWith({ status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] });
    const { runStockMasterSyncJobNow, getStockMasterSyncSchedulerStatus } = await import("../src/services/stockMasterSyncScheduler");

    await runStockMasterSyncJobNow();
    await runStockMasterSyncJobNow();

    const { status } = getStockMasterSyncSchedulerStatus();
    expect(status.history.length).toBeGreaterThanOrEqual(2);
    expect(status.history[0].result).toBe("success");
  });

  describe("startup catch-up", () => {
    it("runs a catch-up on startup when 6:00am has already passed today", async () => {
      vi.useFakeTimers();
      vi.setSystemTime(new Date(2026, 10, 25, 9, 0)); // Wed Nov 25 2026, 9:00 AM
      const scheduleMock = vi.fn();
      vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
      mockSyncCompletesWith({ status: "OK", records_fetched: 0, records_added: 0, duplicates_skipped: 0, errors: [] });
      const { startStockMasterSyncScheduler, getStockMasterSyncSchedulerStatus } = await import("../src/services/stockMasterSyncScheduler");

      startStockMasterSyncScheduler();
      await vi.advanceTimersByTimeAsync(50);

      expect(pyClientPost).toHaveBeenCalledWith("/tally-connect/stock-master-sync/background", {});
      expect(getStockMasterSyncSchedulerStatus().status.lastResult).toBe("success");
    });

    it("does NOT run a catch-up on startup before 6:00am", async () => {
      vi.useFakeTimers();
      vi.setSystemTime(new Date(2026, 10, 25, 5, 0)); // Wed Nov 25 2026, 5:00 AM
      const scheduleMock = vi.fn();
      vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
      const { startStockMasterSyncScheduler, getStockMasterSyncSchedulerStatus } = await import("../src/services/stockMasterSyncScheduler");

      startStockMasterSyncScheduler();
      await vi.advanceTimersByTimeAsync(50);

      expect(pyClientPost).not.toHaveBeenCalled();
      expect(getStockMasterSyncSchedulerStatus().status.lastRun).toBeNull();
    });
  });
});

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Added 2026-12-04 (TASK BATCH item 1 follow-up) — agent_core.tally_history.
// master_sync.run_master_sync() (ledgers/groups/stock items/etc.) was never
// scheduled anywhere before this — only run_stock_and_outstanding_sync()
// was (see stockMasterSyncScheduler.ts), and that function never writes to
// the ledger_master entity type, which is why it sat stale since
// 2026-10-15. Same exact pattern/tests as that scheduler's own test file.

const pyClientPost = vi.fn();
const pyClientGet = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: pyClientGet },
}));

function mockSyncCompletesWith(result: Record<string, unknown>) {
  pyClientPost.mockImplementation((path: string) => {
    if (path === "/tally-connect/master-data-sync/background") return Promise.resolve({ status: "started" });
    throw new Error(`unexpected post to ${path}`);
  });
  pyClientGet.mockImplementation((path: string) => {
    if (path === "/health") return Promise.resolve({ status: "ok" });
    if (path === "/tally-connect/sync-status") {
      return Promise.resolve({ master_data_sync: { status: "success", result } });
    }
    throw new Error(`unexpected get to ${path}`);
  });
}

describe("masterDataSyncScheduler", () => {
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
    mockSyncCompletesWith({ status: "OK", records_fetched: 4254, records_added: 4253, duplicates_skipped: 1, errors: [] });
    const { runMasterDataSyncJobNow, getMasterDataSyncSchedulerStatus } = await import(
      "../src/services/masterDataSyncScheduler"
    );

    await runMasterDataSyncJobNow();

    expect(pyClientPost).toHaveBeenCalledWith("/tally-connect/master-data-sync/background", {});
    expect(pyClientGet).toHaveBeenCalledWith("/tally-connect/sync-status");
    const { status } = getMasterDataSyncSchedulerStatus();
    expect(status.lastResult).toBe("success");
    expect(status.recordsAdded).toBe(4253);
    expect(status.lastSuccess).not.toBeNull();
  });

  it("records TALLY_UNAVAILABLE as an error, never a fabricated success", async () => {
    mockSyncCompletesWith({ status: "TALLY_UNAVAILABLE", records_fetched: 0, records_added: 0, duplicates_skipped: 0, errors: ["Tally HTTP server is not reachable."] });
    const { runMasterDataSyncJobNow, getMasterDataSyncSchedulerStatus } = await import(
      "../src/services/masterDataSyncScheduler"
    );

    await runMasterDataSyncJobNow();

    const { status } = getMasterDataSyncSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("Tally HTTP server is not reachable.");
  });

  it("records COMPANY_MISMATCH as an error with the real message", async () => {
    mockSyncCompletesWith({
      status: "COMPANY_MISMATCH", records_fetched: 0, records_added: 0, duplicates_skipped: 0,
      errors: ["Tally: wrong company open"],
    });
    const { runMasterDataSyncJobNow, getMasterDataSyncSchedulerStatus } = await import(
      "../src/services/masterDataSyncScheduler"
    );

    await runMasterDataSyncJobNow();

    const { status } = getMasterDataSyncSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("Tally: wrong company open");
  });

  it("records a network/HTTP failure as 'error' without throwing", async () => {
    pyClientPost.mockRejectedValue(new Error("FastAPI unreachable"));
    const { runMasterDataSyncJobNow, getMasterDataSyncSchedulerStatus } = await import(
      "../src/services/masterDataSyncScheduler"
    );

    await expect(runMasterDataSyncJobNow()).resolves.toBeUndefined();

    const { status } = getMasterDataSyncSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("FastAPI unreachable");
  });

  it("skips entirely when disabled via Automation Center", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: { masterDataSync: { enabled: false } } };
      throw new Error(`unexpected post to ${path}`);
    });
    const { runMasterDataSyncJobNow, getMasterDataSyncSchedulerStatus } = await import("../src/services/masterDataSyncScheduler");

    await runMasterDataSyncJobNow();

    const { status } = getMasterDataSyncSchedulerStatus();
    expect(status.lastResult).toBe("skipped");
    expect(status.lastReason).toBe("disabled");
  });

  describe("shared-lock conflict (retry, not drop)", () => {
    it("retries every 60s and succeeds once the lock is released, never giving up", async () => {
      vi.useFakeTimers();
      let attempts = 0;
      pyClientPost.mockImplementation((path: string) => {
        if (path === "/tally-connect/master-data-sync/background") {
          attempts += 1;
          if (attempts < 3) return Promise.resolve({ status: "already_running", running_job_type: "stock_master_sync", started_at: "2026-12-04T05:00:00+00:00" });
          return Promise.resolve({ status: "started" });
        }
        throw new Error(`unexpected post to ${path}`);
      });
      pyClientGet.mockImplementation((path: string) => {
        if (path === "/tally-connect/sync-status") {
          return Promise.resolve({ master_data_sync: { status: "success", result: { status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] } } });
        }
        throw new Error(`unexpected get to ${path}`);
      });
      const { runMasterDataSyncJobNow, getMasterDataSyncSchedulerStatus } = await import("../src/services/masterDataSyncScheduler");

      const runPromise = runMasterDataSyncJobNow();
      await vi.advanceTimersByTimeAsync(2 * 60_000 + 500);

      await runPromise;
      expect(attempts).toBe(3);
      const { status } = getMasterDataSyncSchedulerStatus();
      expect(status.lastResult).toBe("success");
    });

    it("gives up after 30 minutes of a still-held lock, with a clear warning and a 'skipped' status", async () => {
      vi.useFakeTimers();
      const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
      pyClientPost.mockImplementation((path: string) => {
        if (path === "/tally-connect/master-data-sync/background") {
          return Promise.resolve({ status: "already_running", running_job_type: "tally_ingestion", started_at: "2026-12-04T05:00:00+00:00" });
        }
        throw new Error(`unexpected post to ${path}`);
      });
      const { runMasterDataSyncJobNow, getMasterDataSyncSchedulerStatus } = await import("../src/services/masterDataSyncScheduler");

      const runPromise = runMasterDataSyncJobNow();
      await vi.advanceTimersByTimeAsync(31 * 60_000);
      await runPromise;

      expect(pyClientGet).not.toHaveBeenCalled();
      const { status } = getMasterDataSyncSchedulerStatus();
      expect(status.lastResult).toBe("skipped");
      expect(status.lastReason).toContain("gave up after 30 minutes");
      expect(status.lastReason).toContain("tally_ingestion");
      expect(warnSpy).toHaveBeenCalledWith(expect.stringContaining("gave up after 30 minutes"));
      warnSpy.mockRestore();
    });
  });

  it("run history accumulates, newest first", async () => {
    mockSyncCompletesWith({ status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] });
    const { runMasterDataSyncJobNow, getMasterDataSyncSchedulerStatus } = await import("../src/services/masterDataSyncScheduler");

    await runMasterDataSyncJobNow();
    await runMasterDataSyncJobNow();

    const { status } = getMasterDataSyncSchedulerStatus();
    expect(status.history.length).toBeGreaterThanOrEqual(2);
    expect(status.history[0].result).toBe("success");
  });

  describe("startup catch-up", () => {
    it("runs a catch-up when 10:35am has already passed today", async () => {
      vi.useFakeTimers();
      vi.setSystemTime(new Date(2026, 11, 4, 11, 0)); // Fri Dec 4 2026, 11:00 AM
      mockSyncCompletesWith({ status: "OK", records_fetched: 0, records_added: 0, duplicates_skipped: 0, errors: [] });
      const { catchUpMasterDataSyncIfNeeded, getMasterDataSyncSchedulerStatus } = await import("../src/services/masterDataSyncScheduler");

      await catchUpMasterDataSyncIfNeeded();

      expect(pyClientPost).toHaveBeenCalledWith("/tally-connect/master-data-sync/background", {});
      expect(getMasterDataSyncSchedulerStatus().status.lastResult).toBe("success");
    });

    it("does NOT run a catch-up before 10:35am", async () => {
      vi.useFakeTimers();
      vi.setSystemTime(new Date(2026, 11, 4, 9, 0)); // Fri Dec 4 2026, 9:00 AM
      const { catchUpMasterDataSyncIfNeeded, getMasterDataSyncSchedulerStatus } = await import("../src/services/masterDataSyncScheduler");

      await catchUpMasterDataSyncIfNeeded();

      expect(pyClientPost).not.toHaveBeenCalled();
      expect(getMasterDataSyncSchedulerStatus().status.lastRun).toBeNull();
    });

    it("startMasterDataSyncScheduler() itself only registers the cron job — it never runs a catch-up", async () => {
      vi.useFakeTimers();
      vi.setSystemTime(new Date(2026, 11, 4, 11, 0));
      const scheduleMock = vi.fn();
      vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
      const { startMasterDataSyncScheduler, getMasterDataSyncSchedulerStatus } = await import("../src/services/masterDataSyncScheduler");

      startMasterDataSyncScheduler();
      await vi.advanceTimersByTimeAsync(50);

      expect(scheduleMock).toHaveBeenCalled();
      expect(pyClientPost).not.toHaveBeenCalled();
      expect(getMasterDataSyncSchedulerStatus().status.lastRun).toBeNull();
    });
  });
});

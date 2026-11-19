import { beforeEach, describe, expect, it, vi } from "vitest";

// Phase 55 — Continuous Business Data Ingestion & Freshness scheduler.
// Tests this scheduler's logic in isolation via runDataIngestionJobNow()
// (never startDataIngestionScheduler(), which would register a real cron
// timer), matching services.tallyIngestionScheduler.test.ts's own
// established convention exactly.

const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: vi.fn() },
}));

describe("dataIngestionScheduler", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
    vi.doUnmock("node-cron"); // the duplicate-prevention test below mocks this; must not leak into later tests
  });

  it("records a successful run with real returned counts", async () => {
    pyClientPost.mockResolvedValue({
      sources: [{ source_id: "sales_data.xlsx", status: "FRESH" }],
      changed_count: 1,
      failed_count: 0,
      not_available_count: 0,
    });
    const { runDataIngestionJobNow, getDataIngestionSchedulerStatus } = await import("../src/services/dataIngestionScheduler");

    await runDataIngestionJobNow();

    expect(pyClientPost).toHaveBeenCalledWith("/data-ingestion/refresh", { role: "md", triggered_by: "scheduler" });
    const { status } = getDataIngestionSchedulerStatus();
    expect(status.lastResult).toBe("success");
    expect(status.changedCount).toBe(1);
    expect(status.failedCount).toBe(0);
    expect(status.lastSuccess).not.toBeNull();
  });

  it("records a partial failure as 'partial_error' with the real per-source errors, never a fabricated success", async () => {
    pyClientPost.mockResolvedValue({
      sources: [{ source_id: "outstanding_data.xlsx", status: "FAILED", last_error: "Reload produced 0 records though 40 were previously present" }],
      changed_count: 0,
      failed_count: 1,
      not_available_count: 0,
    });
    const { runDataIngestionJobNow, getDataIngestionSchedulerStatus } = await import("../src/services/dataIngestionScheduler");

    await runDataIngestionJobNow();

    const { status } = getDataIngestionSchedulerStatus();
    expect(status.lastResult).toBe("partial_error");
    expect(status.failedCount).toBe(1);
    expect(status.lastError).toContain("outstanding_data.xlsx");
  });

  it("records a network/HTTP failure as 'error' without throwing", async () => {
    pyClientPost.mockRejectedValue(new Error("FastAPI unreachable"));
    const { runDataIngestionJobNow, getDataIngestionSchedulerStatus } = await import("../src/services/dataIngestionScheduler");

    await expect(runDataIngestionJobNow()).resolves.toBeUndefined();

    const { status } = getDataIngestionSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("FastAPI unreachable");
    expect(status.lastFailure).not.toBeNull();
  });

  it("a failure here does not throw or affect unrelated scheduler module state", async () => {
    pyClientPost.mockRejectedValue(new Error("boom"));
    const { runDataIngestionJobNow } = await import("../src/services/dataIngestionScheduler");
    const { getSchedulerStatus } = await import("../src/services/scheduler");

    const before = JSON.stringify(getSchedulerStatus());
    await runDataIngestionJobNow();
    const after = JSON.stringify(getSchedulerStatus());

    expect(after).toBe(before);
  });

  it("startDataIngestionScheduler only registers a cron job once, even if called twice (duplicate-prevention, Section 7/16)", async () => {
    const scheduleMock = vi.fn();
    vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
    const { startDataIngestionScheduler } = await import("../src/services/dataIngestionScheduler");

    startDataIngestionScheduler();
    startDataIngestionScheduler();
    startDataIngestionScheduler();

    expect(scheduleMock).toHaveBeenCalledTimes(1);
  });

  it("falls back to the default schedule when DATA_INGESTION_REFRESH_CRON is invalid, never crashing startup", async () => {
    const original = process.env.DATA_INGESTION_REFRESH_CRON;
    process.env.DATA_INGESTION_REFRESH_CRON = "not a cron expression";
    try {
      const { getDataIngestionSchedulerStatus } = await import("../src/services/dataIngestionScheduler");
      expect(getDataIngestionSchedulerStatus().schedule).toBe("*/30 * * * *");
    } finally {
      if (original === undefined) delete process.env.DATA_INGESTION_REFRESH_CRON;
      else process.env.DATA_INGESTION_REFRESH_CRON = original;
    }
  });

  // Phase 64 — per-automation enable/disable, overlap protection, run history.
  it("skips the real refresh entirely when disabled via Automation Center", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: { dataIngestion: { enabled: false } } };
      throw new Error(`unexpected post to ${path}`);
    });
    const { runDataIngestionJobNow, getDataIngestionSchedulerStatus } = await import("../src/services/dataIngestionScheduler");

    await runDataIngestionJobNow();

    const { status } = getDataIngestionSchedulerStatus();
    expect(status.lastResult).toBe("skipped");
    expect(status.lastReason).toBe("disabled");
  });

  it("a second overlapping run is skipped while the first is still in flight", async () => {
    let resolveFirst!: (v: unknown) => void;
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      // Fix 2 (F2) — the job also calls /data-accuracy/refresh right
      // after /data-ingestion/refresh resolves; resolve it immediately
      // (isolated, best-effort — not what this test is about) so only
      // the /data-ingestion/refresh call is the one gated by resolveFirst.
      if (path === "/data-accuracy/refresh?role=md") return Promise.resolve({});
      return new Promise((resolve) => (resolveFirst = resolve));
    });
    const { runDataIngestionJobNow, getDataIngestionSchedulerStatus } = await import("../src/services/dataIngestionScheduler");

    const firstRun = runDataIngestionJobNow();
    while (!resolveFirst) await new Promise((r) => setTimeout(r, 0));
    const secondRun = runDataIngestionJobNow();
    resolveFirst({ sources: [], changed_count: 0, failed_count: 0, not_available_count: 0 });
    await Promise.all([firstRun, secondRun]);

    const refreshCalls = pyClientPost.mock.calls.filter((c) => c[0] === "/data-ingestion/refresh");
    expect(refreshCalls).toHaveLength(1);
    expect(getDataIngestionSchedulerStatus().status.lastResult).toBe("success");
  });

  // Fix 2 (F2, 2026-11-12) — this scheduler's existing 30-minute cycle now
  // also keeps the Data Accuracy report cache warm in the background.
  //
  // Fix, 2026-11-19 — `role` must go in the URL query string, not the
  // JSON body: FastAPI's refresh(role: str) has no path/body annotation,
  // so a bare scalar parameter like this is interpreted as a QUERY
  // parameter (the same convention every other role-gated POST route in
  // this app already uses). The original call sent {role: "md"} as the
  // body with no query string at all, which FastAPI correctly rejected
  // with 422 "field required: role" — confirmed live, 4 times, in
  // logs/express_task.log before this fix.
  it("also refreshes the data-accuracy report cache after a successful run, with role as a query param not a body field", async () => {
    pyClientPost.mockResolvedValue({ sources: [], changed_count: 0, failed_count: 0, not_available_count: 0 });
    const { runDataIngestionJobNow } = await import("../src/services/dataIngestionScheduler");

    await runDataIngestionJobNow();

    expect(pyClientPost).toHaveBeenCalledWith("/data-accuracy/refresh?role=md", {}, 90_000);
  });

  it("a data-accuracy report refresh failure is isolated — dataIngestion's own status stays success", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/data-accuracy/refresh?role=md") throw new Error("tally down");
      return { sources: [], changed_count: 0, failed_count: 0, not_available_count: 0 };
    });
    const { runDataIngestionJobNow, getDataIngestionSchedulerStatus } = await import("../src/services/dataIngestionScheduler");

    await expect(runDataIngestionJobNow()).resolves.toBeUndefined();

    const { status } = getDataIngestionSchedulerStatus();
    expect(status.lastResult).toBe("success");
    expect(status.lastError).toBeUndefined();
  });

  it("run history accumulates, newest first", async () => {
    pyClientPost.mockResolvedValue({ sources: [], changed_count: 0, failed_count: 0, not_available_count: 0 });
    const { runDataIngestionJobNow, getDataIngestionSchedulerStatus } = await import("../src/services/dataIngestionScheduler");

    await runDataIngestionJobNow();
    await runDataIngestionJobNow();

    const { status } = getDataIngestionSchedulerStatus();
    expect(status.history.length).toBeGreaterThanOrEqual(2);
    expect(status.history[0].result).toBe("success");
  });
});

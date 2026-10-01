import { beforeEach, describe, expect, it, vi } from "vitest";

// Phase 27 — Automated Append-Only Tally Ingestion. Tests this scheduler's
// logic in isolation via runTallyIngestionJobNow() (never
// startTallyIngestionScheduler(), which would register a real cron timer),
// matching services.scheduler.test.ts / services.snapshotScheduler.test.ts's
// own existing convention.

const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: vi.fn() },
}));

describe("tallyIngestionScheduler", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
  });

  it("records a successful run with real returned statistics", async () => {
    pyClientPost.mockResolvedValue({
      status: "OK",
      records_fetched: 5,
      records_added: 3,
      duplicates_skipped: 2,
      errors: [],
    });
    const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import(
      "../src/services/tallyIngestionScheduler"
    );

    await runTallyIngestionJobNow();

    expect(pyClientPost).toHaveBeenCalledWith("/tally-connect/ingest-historical", {
      role: "md",
      triggered_by: "scheduler",
    });
    const { status } = getTallyIngestionSchedulerStatus();
    expect(status.lastResult).toBe("success");
    expect(status.recordsAdded).toBe(3);
    expect(status.duplicatesSkipped).toBe(2);
    expect(status.lastSuccess).not.toBeNull();
  });

  it("records TALLY_UNAVAILABLE as 'unavailable', never as a fabricated success", async () => {
    pyClientPost.mockResolvedValue({
      status: "TALLY_UNAVAILABLE",
      records_fetched: 0,
      records_added: 0,
      duplicates_skipped: 0,
      errors: ["Tally HTTP server is not reachable — no data was fetched, nothing was fabricated."],
    });
    const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import(
      "../src/services/tallyIngestionScheduler"
    );

    await runTallyIngestionJobNow();

    const { status } = getTallyIngestionSchedulerStatus();
    expect(status.lastResult).toBe("unavailable");
    expect(status.recordsAdded).toBe(0);
  });

  it("records a network/HTTP failure as 'error' without throwing", async () => {
    pyClientPost.mockRejectedValue(new Error("FastAPI unreachable"));
    const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import(
      "../src/services/tallyIngestionScheduler"
    );

    await expect(runTallyIngestionJobNow()).resolves.toBeUndefined();

    const { status } = getTallyIngestionSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("FastAPI unreachable");
    expect(status.lastFailure).not.toBeNull();
  });

  it("a Tally ingestion failure does not throw or affect unrelated module state", async () => {
    // Isolation check: this scheduler imports nothing from scheduler.ts or
    // snapshotScheduler.ts, so a failure here cannot reach their status.
    pyClientPost.mockRejectedValue(new Error("boom"));
    const { runTallyIngestionJobNow } = await import("../src/services/tallyIngestionScheduler");
    const { getSchedulerStatus } = await import("../src/services/scheduler");

    const before = JSON.stringify(getSchedulerStatus());
    await runTallyIngestionJobNow();
    const after = JSON.stringify(getSchedulerStatus());

    expect(after).toBe(before);
  });

  // Phase 64 — per-automation enable/disable, overlap protection, run history.
  it("skips the real ingestion entirely when disabled via Automation Center", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: { tallyIngestion: { enabled: false } } };
      throw new Error(`unexpected post to ${path}`);
    });
    const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

    await runTallyIngestionJobNow();

    const { status } = getTallyIngestionSchedulerStatus();
    expect(status.lastResult).toBe("skipped");
    expect(status.lastReason).toBe("disabled");
  });

  it("a second overlapping run is skipped while the first is still in flight", async () => {
    let resolveFirst!: (v: unknown) => void;
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      return new Promise((resolve) => (resolveFirst = resolve));
    });
    const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

    const firstRun = runTallyIngestionJobNow();
    while (!resolveFirst) await new Promise((r) => setTimeout(r, 0));
    const secondRun = runTallyIngestionJobNow();
    resolveFirst({ status: "OK", records_fetched: 0, records_added: 0, duplicates_skipped: 0, errors: [] });
    await Promise.all([firstRun, secondRun]);

    const ingestCalls = pyClientPost.mock.calls.filter((c) => c[0] === "/tally-connect/ingest-historical");
    expect(ingestCalls).toHaveLength(1);
  });

  it("run history accumulates, newest first", async () => {
    pyClientPost.mockResolvedValue({ status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] });
    const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

    await runTallyIngestionJobNow();
    await runTallyIngestionJobNow();

    const { status } = getTallyIngestionSchedulerStatus();
    expect(status.history.length).toBeGreaterThanOrEqual(2);
    expect(status.history[0].result).toBe("success");
  });
});

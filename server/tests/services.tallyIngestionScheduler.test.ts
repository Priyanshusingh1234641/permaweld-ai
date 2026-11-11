import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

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
    vi.doUnmock("node-cron");
    vi.useRealTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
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

    // MASTER TASK v3, Part 2 — now passes an explicit, longer timeout
    // (the job does meaningfully more real work per run than the shared
    // 60s pyClient default was sized for — see tallyIngestionScheduler.ts's
    // own INGESTION_TIMEOUT_MS comment).
    expect(pyClientPost).toHaveBeenCalledWith(
      "/tally-connect/ingest-historical",
      { role: "md", triggered_by: "scheduler" },
      180_000
    );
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

  // MASTER TASK v3 — company-targeting fix.
  it("records COMPANY_MISMATCH as 'company_mismatch' with the configured/actual company, and never rebuilds", async () => {
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/tally-connect/ingest-historical") {
        return Promise.resolve({
          status: "COMPANY_MISMATCH",
          records_fetched: 0,
          records_added: 0,
          duplicates_skipped: 0,
          errors: ["Tally: wrong company open (configured 'Permaweld Private Limited 2025-2026', Tally answered 'Permaweld Private Limited (from 1-Apr-24)')"],
          configured_company: "Permaweld Private Limited 2025-2026",
          actual_company: "Permaweld Private Limited (from 1-Apr-24)",
        });
      }
      throw new Error(`unexpected post to ${path}`);
    });
    const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import(
      "../src/services/tallyIngestionScheduler"
    );

    await runTallyIngestionJobNow();

    const { status } = getTallyIngestionSchedulerStatus();
    expect(status.lastResult).toBe("company_mismatch");
    expect(status.configuredCompany).toBe("Permaweld Private Limited 2025-2026");
    expect(status.actualCompany).toBe("Permaweld Private Limited (from 1-Apr-24)");
    expect(status.lastFailure).not.toBeNull();
    // No rebuild call — nothing was ingested, so rebuilding would be pointless.
    const rebuildCalls = pyClientPost.mock.calls.filter((c) => String(c[0]).startsWith("/data-accuracy/rebuild"));
    expect(rebuildCalls).toHaveLength(0);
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
      // MASTER TASK v3, Part 2 — the ingest-historical call is held open
      // via resolveFirst (as before); the analytics-store rebuild call
      // that now follows a successful ingestion resolves immediately,
      // since this test is only exercising overlap protection on the
      // INGESTION call, not the rebuild step.
      if (path.startsWith("/data-accuracy/rebuild")) return Promise.resolve({ status: "OK", errors: [] });
      // MASTER TASK v3, Part 4 — the stock alert check that now also
      // follows a successful ingestion resolves immediately too, same
      // reasoning as the rebuild call above.
      if (path.startsWith("/smart-stock/check-alerts")) return Promise.resolve({ status: "OK", queued: [] });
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

  // MASTER TASK v3, Part 2 — the analytics-store rebuild step added to
  // this job after a successful (or partial) Tally sync.
  describe("analytics store rebuild", () => {
    it("triggers a rebuild after a successful ingestion, with role=md on the URL", async () => {
      pyClientPost.mockImplementation((path: string) => {
        if (path === "/tally-connect/ingest-historical") {
          return Promise.resolve({ status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] });
        }
        if (path === "/data-accuracy/rebuild?role=md") return Promise.resolve({ status: "OK", errors: [] });
        throw new Error(`unexpected post to ${path}`);
      });
      const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      await runTallyIngestionJobNow();

      const { status } = getTallyIngestionSchedulerStatus();
      expect(status.analyticsStoreRebuild.lastResult).toBe("success");
      expect(status.analyticsStoreRebuild.lastSuccess).not.toBeNull();
    });

    it("retries once before recording a rebuild failure", async () => {
      let rebuildCalls = 0;
      pyClientPost.mockImplementation((path: string) => {
        if (path === "/tally-connect/ingest-historical") {
          return Promise.resolve({ status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] });
        }
        if (path === "/data-accuracy/rebuild?role=md") {
          rebuildCalls += 1;
          return Promise.reject(new Error("duckdb locked"));
        }
        throw new Error(`unexpected post to ${path}`);
      });
      const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      await runTallyIngestionJobNow();

      expect(rebuildCalls).toBe(2); // one retry, not left unbounded
      const { status } = getTallyIngestionSchedulerStatus();
      expect(status.analyticsStoreRebuild.lastResult).toBe("error");
      expect(status.analyticsStoreRebuild.lastError).toBe("duckdb locked");
      expect(status.analyticsStoreRebuild.lastFailure).not.toBeNull();
      // The Tally ingestion itself still succeeded — a rebuild failure
      // must never be reported as an ingestion failure.
      expect(status.lastResult).toBe("success");
    });

    it("a retry that succeeds on the second attempt is recorded as success, not error", async () => {
      let rebuildCalls = 0;
      pyClientPost.mockImplementation((path: string) => {
        if (path === "/tally-connect/ingest-historical") {
          return Promise.resolve({ status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] });
        }
        if (path === "/data-accuracy/rebuild?role=md") {
          rebuildCalls += 1;
          if (rebuildCalls === 1) return Promise.reject(new Error("transient"));
          return Promise.resolve({ status: "OK", errors: [] });
        }
        throw new Error(`unexpected post to ${path}`);
      });
      const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      await runTallyIngestionJobNow();

      expect(rebuildCalls).toBe(2);
      const { status } = getTallyIngestionSchedulerStatus();
      expect(status.analyticsStoreRebuild.lastResult).toBe("success");
    });

    it("does not attempt a rebuild when Tally itself is unavailable", async () => {
      pyClientPost.mockImplementation((path: string) => {
        if (path === "/tally-connect/ingest-historical") {
          return Promise.resolve({ status: "TALLY_UNAVAILABLE", records_fetched: 0, records_added: 0, duplicates_skipped: 0, errors: ["unavailable"] });
        }
        throw new Error(`unexpected post to ${path}`);
      });
      const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      await runTallyIngestionJobNow();

      const { status } = getTallyIngestionSchedulerStatus();
      expect(status.analyticsStoreRebuild.lastRun).toBeNull();
    });
  });

  // MASTER TASK v3, Part 4 — the Smart Stock alert check that now also
  // follows a successful (or partial) rebuild, same isolated-failure
  // pattern as the rebuild step itself.
  describe("stock alert check", () => {
    it("runs after a successful ingestion and records the queued count", async () => {
      pyClientPost.mockImplementation((path: string) => {
        if (path === "/tally-connect/ingest-historical") {
          return Promise.resolve({ status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] });
        }
        if (path === "/data-accuracy/rebuild?role=md") return Promise.resolve({ status: "OK", errors: [] });
        if (path === "/smart-stock/check-alerts?role=md") return Promise.resolve({ status: "OK", queued: [{ dedupe_key: "x" }, { dedupe_key: "y" }] });
        throw new Error(`unexpected post to ${path}`);
      });
      const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      await runTallyIngestionJobNow();

      const { status } = getTallyIngestionSchedulerStatus();
      expect(status.stockAlertCheck.lastResult).toBe("success");
      expect(status.stockAlertCheck.queuedCount).toBe(2);
    });

    it("a stock alert check failure is isolated — never reported as an ingestion failure", async () => {
      pyClientPost.mockImplementation((path: string) => {
        if (path === "/tally-connect/ingest-historical") {
          return Promise.resolve({ status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] });
        }
        if (path === "/data-accuracy/rebuild?role=md") return Promise.resolve({ status: "OK", errors: [] });
        if (path === "/smart-stock/check-alerts?role=md") return Promise.reject(new Error("fastapi down"));
        throw new Error(`unexpected post to ${path}`);
      });
      const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      await runTallyIngestionJobNow();

      const { status } = getTallyIngestionSchedulerStatus();
      expect(status.stockAlertCheck.lastResult).toBe("error");
      expect(status.stockAlertCheck.lastError).toBe("fastapi down");
      expect(status.lastResult).toBe("success");
      expect(status.analyticsStoreRebuild.lastResult).toBe("success");
    });

    it("never runs when Tally itself is unavailable", async () => {
      pyClientPost.mockImplementation((path: string) => {
        if (path === "/tally-connect/ingest-historical") {
          return Promise.resolve({ status: "TALLY_UNAVAILABLE", records_fetched: 0, records_added: 0, duplicates_skipped: 0, errors: ["unavailable"] });
        }
        throw new Error(`unexpected post to ${path}`);
      });
      const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      await runTallyIngestionJobNow();

      const { status } = getTallyIngestionSchedulerStatus();
      expect(status.stockAlertCheck.lastRun).toBeNull();
    });
  });

  // MASTER TASK v4 — generalized startup catch-up, 2026-11-11: node-cron
  // missed every tick for hours that day, including this job's own
  // 5:30am run. The real ingestion is dedup/append-only by design, so a
  // late or repeated call is always safe.
  describe("startup catch-up", () => {
    it("runs a catch-up on startup when 5:30am has already passed today", async () => {
      vi.useFakeTimers();
      vi.setSystemTime(new Date(2026, 10, 11, 14, 10)); // Wed Nov 11 2026, 2:10 PM
      const scheduleMock = vi.fn();
      vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
      pyClientPost.mockResolvedValue({ status: "OK", records_fetched: 0, records_added: 0, duplicates_skipped: 0, errors: [] });
      const { startTallyIngestionScheduler, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      startTallyIngestionScheduler();
      await vi.advanceTimersByTimeAsync(50);

      expect(pyClientPost).toHaveBeenCalledWith("/tally-connect/ingest-historical", expect.anything(), expect.anything());
      expect(getTallyIngestionSchedulerStatus().status.lastResult).toBe("success");
    });

    it("does NOT run a catch-up on startup before 5:30am", async () => {
      vi.useFakeTimers();
      vi.setSystemTime(new Date(2026, 10, 11, 5, 0)); // Wed Nov 11 2026, 5:00 AM
      const scheduleMock = vi.fn();
      vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
      const { startTallyIngestionScheduler, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      startTallyIngestionScheduler();
      await vi.advanceTimersByTimeAsync(50);

      expect(pyClientPost).not.toHaveBeenCalled();
      expect(getTallyIngestionSchedulerStatus().status.lastRun).toBeNull();
    });
  });
});

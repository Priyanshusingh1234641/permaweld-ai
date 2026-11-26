import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Phase 27 — Automated Append-Only Tally Ingestion. Tests this scheduler's
// logic in isolation via runTallyIngestionJobNow() (never
// startTallyIngestionScheduler(), which would register a real cron timer),
// matching services.scheduler.test.ts / services.snapshotScheduler.test.ts's
// own existing convention.
//
// Owner request, 2026-11-25 — rewritten for the background-job pattern:
// the real ingestion call takes 4-8+ minutes, so this scheduler now
// POSTs /tally-connect/ingest-historical/background (returns almost
// instantly: started | already_running) and polls GET /tally-connect/
// sync-status until the job type "tally_ingestion" leaves "running".
// Every test below mocks BOTH pyClient.post and pyClient.get; the
// result shape returned by sync-status mirrors agent_core.tally_
// history.sync_run_status.JobRunStatus.to_dict() exactly.

const pyClientPost = vi.fn();
const pyClientGet = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: pyClientGet },
}));

/** Configures the mocks so one ingestion run starts successfully and
 * the very next status poll reports it already finished with `result`
 * (sync_run_status's own status, not the nested ingestion result) —
 * the common case every test below that doesn't care about poll timing
 * uses. Rebuild/stock-alert calls resolve to a benign default unless a
 * test overrides pyClientPost itself afterward. */
function mockIngestionCompletesWith(result: Record<string, unknown>) {
  pyClientPost.mockImplementation((path: string) => {
    if (path === "/tally-connect/ingest-historical/background") return Promise.resolve({ status: "started" });
    if (path === "/data-accuracy/rebuild?role=md") return Promise.resolve({ status: "OK", errors: [] });
    if (path === "/smart-stock/check-alerts?role=md") return Promise.resolve({ status: "OK", queued: [] });
    throw new Error(`unexpected post to ${path}`);
  });
  pyClientGet.mockImplementation((path: string) => {
    if (path === "/health") return Promise.resolve({ status: "ok" }); // waitForFastApiHealthy's own call, on the startup catch-up path
    if (path === "/tally-connect/sync-status") {
      return Promise.resolve({ tally_ingestion: { status: "success", result } });
    }
    throw new Error(`unexpected get to ${path}`);
  });
}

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
    mockIngestionCompletesWith({ status: "OK", records_fetched: 5, records_added: 3, duplicates_skipped: 2, errors: [] });
    const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import(
      "../src/services/tallyIngestionScheduler"
    );

    await runTallyIngestionJobNow();

    expect(pyClientPost).toHaveBeenCalledWith("/tally-connect/ingest-historical/background", {});
    expect(pyClientGet).toHaveBeenCalledWith("/tally-connect/sync-status");
    const { status } = getTallyIngestionSchedulerStatus();
    expect(status.lastResult).toBe("success");
    expect(status.recordsAdded).toBe(3);
    expect(status.duplicatesSkipped).toBe(2);
    expect(status.lastSuccess).not.toBeNull();
  });

  it("records TALLY_UNAVAILABLE as 'unavailable', never as a fabricated success", async () => {
    mockIngestionCompletesWith({
      status: "TALLY_UNAVAILABLE", records_fetched: 0, records_added: 0, duplicates_skipped: 0,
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
    mockIngestionCompletesWith({
      status: "COMPANY_MISMATCH", records_fetched: 0, records_added: 0, duplicates_skipped: 0,
      errors: ["Tally: wrong company open (configured 'Permaweld Private Limited 2025-2026', Tally answered 'Permaweld Private Limited (from 1-Apr-24)')"],
      configured_company: "Permaweld Private Limited 2025-2026",
      actual_company: "Permaweld Private Limited (from 1-Apr-24)",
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

  it("records the background job's own reported error, never a fabricated success", async () => {
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/tally-connect/ingest-historical/background") return Promise.resolve({ status: "started" });
      throw new Error(`unexpected post to ${path}`);
    });
    pyClientGet.mockImplementation((path: string) => {
      if (path === "/tally-connect/sync-status") {
        return Promise.resolve({ tally_ingestion: { status: "error", error: "RuntimeError: Tally connection reset mid-fetch" } });
      }
      throw new Error(`unexpected get to ${path}`);
    });
    const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

    await runTallyIngestionJobNow();

    const { status } = getTallyIngestionSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("RuntimeError: Tally connection reset mid-fetch");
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

  // Fix, 2026-11-26 — a shared-lock conflict used to be an immediate,
  // permanent-for-the-day skip; it now queues and retries (every 60s, up
  // to 30 minutes) before giving up. These two tests replace the old
  // single-attempt "is skipped" test.
  describe("shared-lock conflict (retry, not drop)", () => {
    it("retries every 60s and succeeds once the lock is released, never giving up", async () => {
      vi.useFakeTimers();
      let attempts = 0;
      pyClientPost.mockImplementation((path: string) => {
        if (path === "/tally-connect/ingest-historical/background") {
          attempts += 1;
          if (attempts < 3) return Promise.resolve({ status: "already_running", running_job_type: "stock_master_sync", started_at: "2026-11-26T05:00:00+00:00" });
          return Promise.resolve({ status: "started" });
        }
        if (path === "/data-accuracy/rebuild?role=md") return Promise.resolve({ status: "OK", errors: [] });
        if (path === "/smart-stock/check-alerts?role=md") return Promise.resolve({ status: "OK", queued: [] });
        throw new Error(`unexpected post to ${path}`);
      });
      pyClientGet.mockImplementation((path: string) => {
        if (path === "/tally-connect/sync-status") {
          return Promise.resolve({ tally_ingestion: { status: "success", result: { status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] } } });
        }
        throw new Error(`unexpected get to ${path}`);
      });
      const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      const runPromise = runTallyIngestionJobNow();
      await vi.advanceTimersByTimeAsync(2 * 60_000 + 500); // two 60s retries elapse

      await runPromise;
      expect(attempts).toBe(3); // two conflicts, then success — never gave up
      const { status } = getTallyIngestionSchedulerStatus();
      expect(status.lastResult).toBe("success");
    });

    it("gives up after 30 minutes of a still-held lock, with a clear warning and a 'skipped' status", async () => {
      vi.useFakeTimers();
      const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
      pyClientPost.mockImplementation((path: string) => {
        if (path === "/tally-connect/ingest-historical/background") {
          return Promise.resolve({ status: "already_running", running_job_type: "stock_master_sync", started_at: "2026-11-26T05:00:00+00:00" });
        }
        throw new Error(`unexpected post to ${path}`);
      });
      const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      const runPromise = runTallyIngestionJobNow();
      await vi.advanceTimersByTimeAsync(31 * 60_000);
      await runPromise;

      expect(pyClientGet).not.toHaveBeenCalled(); // never actually started, so never polls
      const { status } = getTallyIngestionSchedulerStatus();
      expect(status.lastResult).toBe("skipped");
      expect(status.lastReason).toContain("gave up after 30 minutes");
      expect(status.lastReason).toContain("stock_master_sync");
      expect(warnSpy).toHaveBeenCalledWith(expect.stringContaining("gave up after 30 minutes"));
      warnSpy.mockRestore();
    });
  });

  it("a second overlapping Node-side invocation is skipped while the first is still polling", async () => {
    let resolveStatusPoll!: (v: unknown) => void;
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      if (path === "/tally-connect/ingest-historical/background") return Promise.resolve({ status: "started" });
      if (path.startsWith("/data-accuracy/rebuild")) return Promise.resolve({ status: "OK", errors: [] });
      if (path.startsWith("/smart-stock/check-alerts")) return Promise.resolve({ status: "OK", queued: [] });
      throw new Error(`unexpected post to ${path}`);
    });
    pyClientGet.mockImplementation((path: string) => {
      if (path === "/tally-connect/sync-status") return new Promise((resolve) => (resolveStatusPoll = resolve));
      throw new Error(`unexpected get to ${path}`);
    });
    const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

    const firstRun = runTallyIngestionJobNow();
    while (!resolveStatusPoll) await new Promise((r) => setTimeout(r, 0));
    const secondRun = runTallyIngestionJobNow();
    resolveStatusPoll({ tally_ingestion: { status: "success", result: { status: "OK", records_fetched: 0, records_added: 0, duplicates_skipped: 0, errors: [] } } });
    await Promise.all([firstRun, secondRun]);

    const startCalls = pyClientPost.mock.calls.filter((c) => c[0] === "/tally-connect/ingest-historical/background");
    expect(startCalls).toHaveLength(1);
    const { status } = getTallyIngestionSchedulerStatus();
    expect(status.lastResult).toBe("success"); // the one run that actually happened succeeded
  });

  it("run history accumulates, newest first", async () => {
    mockIngestionCompletesWith({ status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] });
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
      mockIngestionCompletesWith({ status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] });
      const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      await runTallyIngestionJobNow();

      const { status } = getTallyIngestionSchedulerStatus();
      expect(status.analyticsStoreRebuild.lastResult).toBe("success");
      expect(status.analyticsStoreRebuild.lastSuccess).not.toBeNull();
      expect(pyClientPost).toHaveBeenCalledWith("/data-accuracy/rebuild?role=md", {}, 180_000);
    });

    it("retries once before recording a rebuild failure", async () => {
      let rebuildCalls = 0;
      pyClientPost.mockImplementation((path: string) => {
        if (path === "/tally-connect/ingest-historical/background") return Promise.resolve({ status: "started" });
        if (path === "/data-accuracy/rebuild?role=md") {
          rebuildCalls += 1;
          return Promise.reject(new Error("duckdb locked"));
        }
        throw new Error(`unexpected post to ${path}`);
      });
      pyClientGet.mockImplementation((path: string) => {
        if (path === "/tally-connect/sync-status") {
          return Promise.resolve({ tally_ingestion: { status: "success", result: { status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] } } });
        }
        throw new Error(`unexpected get to ${path}`);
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
        if (path === "/tally-connect/ingest-historical/background") return Promise.resolve({ status: "started" });
        if (path === "/data-accuracy/rebuild?role=md") {
          rebuildCalls += 1;
          if (rebuildCalls === 1) return Promise.reject(new Error("transient"));
          return Promise.resolve({ status: "OK", errors: [] });
        }
        throw new Error(`unexpected post to ${path}`);
      });
      pyClientGet.mockImplementation((path: string) => {
        if (path === "/tally-connect/sync-status") {
          return Promise.resolve({ tally_ingestion: { status: "success", result: { status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] } } });
        }
        throw new Error(`unexpected get to ${path}`);
      });
      const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      await runTallyIngestionJobNow();

      expect(rebuildCalls).toBe(2);
      const { status } = getTallyIngestionSchedulerStatus();
      expect(status.analyticsStoreRebuild.lastResult).toBe("success");
    });

    it("does not attempt a rebuild when Tally itself is unavailable", async () => {
      mockIngestionCompletesWith({ status: "TALLY_UNAVAILABLE", records_fetched: 0, records_added: 0, duplicates_skipped: 0, errors: ["unavailable"] });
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
        if (path === "/tally-connect/ingest-historical/background") return Promise.resolve({ status: "started" });
        if (path === "/data-accuracy/rebuild?role=md") return Promise.resolve({ status: "OK", errors: [] });
        if (path === "/smart-stock/check-alerts?role=md") return Promise.resolve({ status: "OK", queued: [{ dedupe_key: "x" }, { dedupe_key: "y" }] });
        throw new Error(`unexpected post to ${path}`);
      });
      pyClientGet.mockImplementation((path: string) => {
        if (path === "/tally-connect/sync-status") {
          return Promise.resolve({ tally_ingestion: { status: "success", result: { status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] } } });
        }
        throw new Error(`unexpected get to ${path}`);
      });
      const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      await runTallyIngestionJobNow();

      const { status } = getTallyIngestionSchedulerStatus();
      expect(status.stockAlertCheck.lastResult).toBe("success");
      expect(status.stockAlertCheck.queuedCount).toBe(2);
    });

    it("a stock alert check failure is isolated — never reported as an ingestion failure", async () => {
      pyClientPost.mockImplementation((path: string) => {
        if (path === "/tally-connect/ingest-historical/background") return Promise.resolve({ status: "started" });
        if (path === "/data-accuracy/rebuild?role=md") return Promise.resolve({ status: "OK", errors: [] });
        if (path === "/smart-stock/check-alerts?role=md") return Promise.reject(new Error("fastapi down"));
        throw new Error(`unexpected post to ${path}`);
      });
      pyClientGet.mockImplementation((path: string) => {
        if (path === "/tally-connect/sync-status") {
          return Promise.resolve({ tally_ingestion: { status: "success", result: { status: "OK", records_fetched: 1, records_added: 1, duplicates_skipped: 0, errors: [] } } });
        }
        throw new Error(`unexpected get to ${path}`);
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
      mockIngestionCompletesWith({ status: "TALLY_UNAVAILABLE", records_fetched: 0, records_added: 0, duplicates_skipped: 0, errors: ["unavailable"] });
      const { runTallyIngestionJobNow, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      await runTallyIngestionJobNow();

      const { status } = getTallyIngestionSchedulerStatus();
      expect(status.stockAlertCheck.lastRun).toBeNull();
    });
  });

  // MASTER TASK v4 — generalized startup catch-up, 2026-11-11: node-cron
  // missed every tick for hours that day, including this job's own
  // scheduled run. The real ingestion is dedup/append-only by design, so
  // a late or repeated call is always safe.
  //
  // Fix, 2026-11-26 — catch-up is no longer fired from inside
  // startTallyIngestionScheduler() (that used to race stockMasterSync's
  // own independent catch-up; see index.ts's own sequencing comment).
  // These tests now call catchUpTallyIngestionIfNeeded() directly —
  // startTallyIngestionScheduler() itself only ever registers the cron
  // job, never runs a catch-up. Schedule is now 10:45am IST.
  describe("startup catch-up", () => {
    it("runs a catch-up when 10:45am has already passed today", async () => {
      vi.useFakeTimers();
      vi.setSystemTime(new Date(2026, 10, 11, 14, 10)); // Wed Nov 11 2026, 2:10 PM
      mockIngestionCompletesWith({ status: "OK", records_fetched: 0, records_added: 0, duplicates_skipped: 0, errors: [] });
      const { catchUpTallyIngestionIfNeeded, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      await catchUpTallyIngestionIfNeeded();

      expect(pyClientPost).toHaveBeenCalledWith("/tally-connect/ingest-historical/background", {});
      expect(getTallyIngestionSchedulerStatus().status.lastResult).toBe("success");
    });

    it("does NOT run a catch-up before 10:45am", async () => {
      vi.useFakeTimers();
      vi.setSystemTime(new Date(2026, 10, 11, 10, 0)); // Wed Nov 11 2026, 10:00 AM
      const { catchUpTallyIngestionIfNeeded, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      await catchUpTallyIngestionIfNeeded();

      expect(pyClientPost).not.toHaveBeenCalled();
      expect(getTallyIngestionSchedulerStatus().status.lastRun).toBeNull();
    });

    it("startTallyIngestionScheduler() itself only registers the cron job — it never runs a catch-up", async () => {
      vi.useFakeTimers();
      vi.setSystemTime(new Date(2026, 10, 11, 14, 10)); // well after 10:45am
      const scheduleMock = vi.fn();
      vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
      const { startTallyIngestionScheduler, getTallyIngestionSchedulerStatus } = await import("../src/services/tallyIngestionScheduler");

      startTallyIngestionScheduler();
      await vi.advanceTimersByTimeAsync(50);

      expect(scheduleMock).toHaveBeenCalled();
      expect(pyClientPost).not.toHaveBeenCalled();
      expect(getTallyIngestionSchedulerStatus().status.lastRun).toBeNull();
    });
  });
});

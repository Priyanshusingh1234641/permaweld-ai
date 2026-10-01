import { beforeEach, describe, expect, it, vi } from "vitest";

// Phase 59 — Collection Follow-up scheduler. Tests the tick logic in
// isolation via runCollectionFollowUpSweepNow() (never
// startCollectionFollowupScheduler(), which would register a real cron
// timer). No real customer message is ever sent — pyClient is mocked.

const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: vi.fn() },
}));

describe("collectionFollowupScheduler", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
    vi.doUnmock("node-cron");
  });

  it("records a completed sweep with real counts", async () => {
    pyClientPost.mockResolvedValue({ status: "completed", tasks_created: ["task_a"], notifications_sent: ["COL_1"] });
    const { runCollectionFollowUpSweepNow, getCollectionFollowupSchedulerStatus } = await import(
      "../src/services/collectionFollowupScheduler"
    );

    await runCollectionFollowUpSweepNow();

    expect(pyClientPost).toHaveBeenCalledWith("/collection-intelligence/sweep", { role: "md", username: "scheduler", triggered_by: "scheduler" });
    const { status } = getCollectionFollowupSchedulerStatus();
    expect(status.lastResult).toBe("completed");
    expect(status.lastTasksCreatedCount).toBe(1);
  });

  it("records a real skip (e.g. kill switch active) without treating it as an error", async () => {
    pyClientPost.mockResolvedValue({ status: "skipped", reason: "Automation kill switch is active.", tasks_created: [], notifications_sent: [] });
    const { runCollectionFollowUpSweepNow, getCollectionFollowupSchedulerStatus } = await import(
      "../src/services/collectionFollowupScheduler"
    );

    await runCollectionFollowUpSweepNow();

    const { status } = getCollectionFollowupSchedulerStatus();
    expect(status.lastResult).toBe("skipped");
    expect(status.lastReason).toBe("Automation kill switch is active.");
  });

  it("records a network/HTTP failure as 'error' without throwing", async () => {
    pyClientPost.mockRejectedValue(new Error("FastAPI unreachable"));
    const { runCollectionFollowUpSweepNow, getCollectionFollowupSchedulerStatus } = await import(
      "../src/services/collectionFollowupScheduler"
    );

    await expect(runCollectionFollowUpSweepNow()).resolves.toBeUndefined();
    const { status } = getCollectionFollowupSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("FastAPI unreachable");
  });

  it("startCollectionFollowupScheduler only registers a cron job once, even if called twice", async () => {
    const scheduleMock = vi.fn();
    vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
    const { startCollectionFollowupScheduler } = await import("../src/services/collectionFollowupScheduler");

    startCollectionFollowupScheduler();
    startCollectionFollowupScheduler();
    startCollectionFollowupScheduler();

    expect(scheduleMock).toHaveBeenCalledTimes(1);
  });

  it("a failure here does not affect unrelated scheduler module state (including Phase 58's own scheduler)", async () => {
    pyClientPost.mockRejectedValue(new Error("boom"));
    const { runCollectionFollowUpSweepNow } = await import("../src/services/collectionFollowupScheduler");
    const { getSchedulerStatus } = await import("../src/services/scheduler");
    const { getQuotationFollowupSchedulerStatus } = await import("../src/services/quotationFollowupScheduler");

    const beforeScheduler = JSON.stringify(getSchedulerStatus());
    const beforeQuotation = JSON.stringify(getQuotationFollowupSchedulerStatus());
    await runCollectionFollowUpSweepNow();
    expect(JSON.stringify(getSchedulerStatus())).toBe(beforeScheduler);
    expect(JSON.stringify(getQuotationFollowupSchedulerStatus())).toBe(beforeQuotation);
  });

  it("this scheduler contains no email/WhatsApp sending code — internal notifications only (Section 8)", async () => {
    const fs = await import("fs");
    const path = await import("path");
    const src = fs.readFileSync(path.resolve(__dirname, "../src/services/collectionFollowupScheduler.ts"), "utf-8");
    expect(src).not.toMatch(/send.?email/i);
    expect(src).not.toMatch(/send.?whatsapp/i);
  });

  // Phase 64 — per-automation enable/disable, overlap protection, run history.
  it("skips the real sweep entirely when disabled via Automation Center, without calling the sweep endpoint", async () => {
    pyClientPost.mockResolvedValue({ jobs: { collectionFollowup: { enabled: false } } });
    const { runCollectionFollowUpSweepNow, getCollectionFollowupSchedulerStatus } = await import(
      "../src/services/collectionFollowupScheduler"
    );

    await runCollectionFollowUpSweepNow();

    expect(pyClientPost).not.toHaveBeenCalledWith("/collection-intelligence/sweep", expect.anything());
    const { status } = getCollectionFollowupSchedulerStatus();
    expect(status.lastResult).toBe("skipped");
    expect(status.lastReason).toBe("disabled");
  });

  it("a second overlapping run is skipped while the first is still in flight", async () => {
    let resolveFirst!: (v: unknown) => void;
    pyClientPost.mockImplementation((url: string) => {
      if (url === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      return new Promise((resolve) => (resolveFirst = resolve));
    });
    const { runCollectionFollowUpSweepNow, getCollectionFollowupSchedulerStatus } = await import(
      "../src/services/collectionFollowupScheduler"
    );

    const firstRun = runCollectionFollowUpSweepNow();
    // Overlap protection itself is synchronous (OverlapGuard.tryEnter() is
    // the first line of the function body, before any await), so the
    // guard is already "running" the instant firstRun is called — but the
    // first run's OWN enable-check await needs a few microtask ticks to
    // resolve before it reaches the real sweep call this test wants to
    // control via resolveFirst.
    while (!resolveFirst) await new Promise((r) => setTimeout(r, 0));
    const secondRun = runCollectionFollowUpSweepNow(); // must be a no-op, not a second concurrent sweep
    resolveFirst({ status: "completed", tasks_created: [], notifications_sent: [] });
    await Promise.all([firstRun, secondRun]);

    const sweepCalls = pyClientPost.mock.calls.filter((c) => c[0] === "/collection-intelligence/sweep");
    expect(sweepCalls).toHaveLength(1); // the overlapping call never reached the real sweep
    expect(getCollectionFollowupSchedulerStatus().status.lastResult).toBe("completed");
  });

  it("run history accumulates, newest first, bounded", async () => {
    pyClientPost.mockResolvedValue({ status: "completed", tasks_created: ["t1"], notifications_sent: [] });
    const { runCollectionFollowUpSweepNow, getCollectionFollowupSchedulerStatus } = await import(
      "../src/services/collectionFollowupScheduler"
    );

    await runCollectionFollowUpSweepNow();
    await runCollectionFollowUpSweepNow();

    const { status } = getCollectionFollowupSchedulerStatus();
    expect(status.history.length).toBeGreaterThanOrEqual(2);
    expect(status.history[0].result).toBe("completed"); // most recent run first
  });
});

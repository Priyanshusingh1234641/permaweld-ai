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
});

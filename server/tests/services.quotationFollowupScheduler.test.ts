import { beforeEach, describe, expect, it, vi } from "vitest";

// Phase 58 — Quotation Follow-up scheduler. Tests the tick logic in
// isolation via runQuotationFollowUpSweepNow() (never
// startQuotationFollowupScheduler(), which would register a real cron
// timer). No real customer message is ever sent — pyClient is mocked.

const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: vi.fn() },
}));

describe("quotationFollowupScheduler", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
    vi.doUnmock("node-cron");
  });

  it("records a completed sweep with real counts", async () => {
    pyClientPost.mockResolvedValue({ status: "completed", expired: ["Q-1/09", "Q-2/09"], tasks_created: ["task_a"], notifications_sent: ["QFU_1"] });
    const { runQuotationFollowUpSweepNow, getQuotationFollowupSchedulerStatus } = await import("../src/services/quotationFollowupScheduler");

    await runQuotationFollowUpSweepNow();

    expect(pyClientPost).toHaveBeenCalledWith("/quotation-followup/sweep", { role: "md", username: "scheduler", triggered_by: "scheduler" });
    const { status } = getQuotationFollowupSchedulerStatus();
    expect(status.lastResult).toBe("completed");
    expect(status.lastExpiredCount).toBe(2);
    expect(status.lastTasksCreatedCount).toBe(1);
  });

  it("records a real skip (e.g. kill switch active) without treating it as an error", async () => {
    pyClientPost.mockResolvedValue({ status: "skipped", reason: "Automation kill switch is active.", expired: [], tasks_created: [], notifications_sent: [] });
    const { runQuotationFollowUpSweepNow, getQuotationFollowupSchedulerStatus } = await import("../src/services/quotationFollowupScheduler");

    await runQuotationFollowUpSweepNow();

    const { status } = getQuotationFollowupSchedulerStatus();
    expect(status.lastResult).toBe("skipped");
    expect(status.lastReason).toBe("Automation kill switch is active.");
  });

  it("records a network/HTTP failure as 'error' without throwing", async () => {
    pyClientPost.mockRejectedValue(new Error("FastAPI unreachable"));
    const { runQuotationFollowUpSweepNow, getQuotationFollowupSchedulerStatus } = await import("../src/services/quotationFollowupScheduler");

    await expect(runQuotationFollowUpSweepNow()).resolves.toBeUndefined();
    const { status } = getQuotationFollowupSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("FastAPI unreachable");
  });

  it("startQuotationFollowupScheduler only registers a cron job once, even if called twice", async () => {
    const scheduleMock = vi.fn();
    vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
    const { startQuotationFollowupScheduler } = await import("../src/services/quotationFollowupScheduler");

    startQuotationFollowupScheduler();
    startQuotationFollowupScheduler();
    startQuotationFollowupScheduler();

    expect(scheduleMock).toHaveBeenCalledTimes(1);
  });

  it("a failure here does not affect unrelated scheduler module state", async () => {
    pyClientPost.mockRejectedValue(new Error("boom"));
    const { runQuotationFollowUpSweepNow } = await import("../src/services/quotationFollowupScheduler");
    const { getSchedulerStatus } = await import("../src/services/scheduler");

    const before = JSON.stringify(getSchedulerStatus());
    await runQuotationFollowUpSweepNow();
    const after = JSON.stringify(getSchedulerStatus());

    expect(after).toBe(before);
  });

  it("this scheduler contains no email/WhatsApp sending code — internal notifications only (Section 6)", async () => {
    const fs = await import("fs");
    const path = await import("path");
    const src = fs.readFileSync(path.resolve(__dirname, "../src/services/quotationFollowupScheduler.ts"), "utf-8");
    expect(src).not.toMatch(/send.?email/i);
    expect(src).not.toMatch(/send.?whatsapp/i);
  });
});

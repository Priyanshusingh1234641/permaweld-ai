import { beforeEach, describe, expect, it, vi } from "vitest";

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: pyClientGet, post: pyClientPost },
}));

describe("businessReportDigestScheduler", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
  });

  it("calls queue-test-send with role=md and records success", async () => {
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      return Promise.resolve({ status: "OK", outbox_id: "abc", queued_at: "x" });
    });
    const { runBusinessReportDigestJobNow, getBusinessReportDigestSchedulerStatus } = await import(
      "../src/services/businessReportDigestScheduler"
    );

    await runBusinessReportDigestJobNow();

    expect(pyClientPost).toHaveBeenCalledWith("/business-report-digest/queue-test-send?role=md", {});
    const { status } = getBusinessReportDigestSchedulerStatus();
    expect(status.lastResult).toBe("success");
    expect(status.lastOutboxId).toBe("abc");
  });

  it("is skipped when disabled via the Automation Center", async () => {
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: { businessReportDigest: { enabled: false } } });
      throw new Error("should not reach queue-test-send");
    });
    const { runBusinessReportDigestJobNow, getBusinessReportDigestSchedulerStatus } = await import(
      "../src/services/businessReportDigestScheduler"
    );

    await runBusinessReportDigestJobNow();

    expect(getBusinessReportDigestSchedulerStatus().status.lastResult).toBe("skipped");
  });

  it("records a failure in its own isolated status, never throwing", async () => {
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      return Promise.reject(new Error("fastapi down"));
    });
    const { runBusinessReportDigestJobNow, getBusinessReportDigestSchedulerStatus } = await import(
      "../src/services/businessReportDigestScheduler"
    );

    await runBusinessReportDigestJobNow();

    const { status } = getBusinessReportDigestSchedulerStatus();
    expect(status.lastResult).toBe("error");
    expect(status.lastError).toBe("fastapi down");
  });

  it("runs Monday through Saturday, never Sunday — cron day-of-week is 1-6", async () => {
    const { getBusinessReportDigestSchedulerStatus } = await import("../src/services/businessReportDigestScheduler");
    expect(getBusinessReportDigestSchedulerStatus().schedule).toBe("0 19 * * 1-6");
  });
});

import { beforeEach, describe, expect, it, vi } from "vitest";

// Phase 57 — Daily Business Report scheduler. Tests this scheduler's
// tick logic in isolation via runDailyReportTickNow() (never
// startDailyReportScheduler(), which would register a real cron timer),
// matching the established convention every other isolated scheduler's
// own test file already uses. No real email/WhatsApp send occurs in any
// of these tests — pyClient itself is mocked.

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: (...args: unknown[]) => pyClientGet(...args), post: (...args: unknown[]) => pyClientPost(...args) },
}));

function isoNowAtUtc(hh: number, mm: number): void {
  // dailyReportScheduler computes "now in Asia/Kolkata" as UTC+5:30 —
  // freeze the system clock at a UTC time such that IST = hh:mm.
  const utcH = (hh - 5 + 24) % 24;
  const utcM = mm - 30;
  const adjH = utcM < 0 ? (utcH - 1 + 24) % 24 : utcH;
  const adjM = utcM < 0 ? utcM + 60 : utcM;
  const now = new Date(Date.UTC(2026, 8, 30, adjH, adjM, 0));
  vi.setSystemTime(now);
}

describe("dailyReportScheduler", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
    vi.useRealTimers();
  });

  it("is not due before the configured send time — never triggers a send", async () => {
    vi.useFakeTimers();
    isoNowAtUtc(8, 0); // 08:00 IST, before the default 09:00
    pyClientGet.mockResolvedValue({ enabled: true, send_time: "09:00", timezone: "Asia/Kolkata" });
    // Phase 64 — the automation-level enable/disable check also calls
    // pyClient.post (a separate endpoint); real coverage for THAT check
    // lives in its own test below ("skips entirely when disabled via
    // Automation Center"). This test's own concern — a real send is never
    // triggered before the configured time — is asserted against the
    // specific send endpoint, not "never called at all."
    pyClientPost.mockResolvedValue({ jobs: { dailyReport: { enabled: true } } });
    const { runDailyReportTickNow, getDailyReportSchedulerStatus } = await import("../src/services/dailyReportScheduler");

    await runDailyReportTickNow();

    expect(pyClientPost).not.toHaveBeenCalledWith("/daily-report/send", expect.anything());
    expect(getDailyReportSchedulerStatus().status.lastResult).toBe("not_due");
    vi.useRealTimers();
  });

  it("triggers a real send call once the configured time arrives, when enabled", async () => {
    vi.useFakeTimers();
    isoNowAtUtc(9, 2); // 09:02 IST — within the 5-minute due window for 09:00
    pyClientGet.mockResolvedValue({ enabled: true, send_time: "09:00", timezone: "Asia/Kolkata" });
    pyClientPost.mockResolvedValue({ status: "completed" });
    const { runDailyReportTickNow, getDailyReportSchedulerStatus } = await import("../src/services/dailyReportScheduler");

    await runDailyReportTickNow();

    expect(pyClientPost).toHaveBeenCalledWith("/daily-report/send", { role: "md", username: "scheduler", triggered_by: "scheduler" });
    expect(getDailyReportSchedulerStatus().status.lastResult).toBe("sent");
    vi.useRealTimers();
  });

  it("never triggers a send when reporting is disabled, regardless of time", async () => {
    vi.useFakeTimers();
    isoNowAtUtc(9, 0);
    pyClientGet.mockResolvedValue({ enabled: false, send_time: "09:00", timezone: "Asia/Kolkata" });
    pyClientPost.mockResolvedValue({ jobs: { dailyReport: { enabled: true } } });
    const { runDailyReportTickNow, getDailyReportSchedulerStatus } = await import("../src/services/dailyReportScheduler");

    await runDailyReportTickNow();

    expect(pyClientPost).not.toHaveBeenCalledWith("/daily-report/send", expect.anything());
    expect(getDailyReportSchedulerStatus().status.lastReason).toContain("disabled");
    vi.useRealTimers();
  });

  it("records a 'skipped' result (e.g. kill switch active) without treating it as an error", async () => {
    vi.useFakeTimers();
    isoNowAtUtc(9, 1);
    pyClientGet.mockResolvedValue({ enabled: true, send_time: "09:00", timezone: "Asia/Kolkata" });
    pyClientPost.mockResolvedValue({ status: "skipped", reason: "Automation kill switch is active." });
    const { runDailyReportTickNow, getDailyReportSchedulerStatus } = await import("../src/services/dailyReportScheduler");

    await runDailyReportTickNow();

    expect(getDailyReportSchedulerStatus().status.lastResult).toBe("skipped");
    expect(getDailyReportSchedulerStatus().status.lastReason).toBe("Automation kill switch is active.");
    vi.useRealTimers();
  });

  it("records a network/HTTP failure as 'error' without throwing", async () => {
    pyClientGet.mockRejectedValue(new Error("FastAPI unreachable"));
    const { runDailyReportTickNow, getDailyReportSchedulerStatus } = await import("../src/services/dailyReportScheduler");

    await expect(runDailyReportTickNow()).resolves.toBeUndefined();
    expect(getDailyReportSchedulerStatus().status.lastResult).toBe("error");
    expect(getDailyReportSchedulerStatus().status.lastError).toBe("FastAPI unreachable");
  });

  it("startDailyReportScheduler only registers a cron job once, even if called twice (duplicate-prevention)", async () => {
    const scheduleMock = vi.fn();
    vi.doMock("node-cron", () => ({ default: { schedule: scheduleMock, validate: () => true } }));
    const { startDailyReportScheduler } = await import("../src/services/dailyReportScheduler");

    startDailyReportScheduler();
    startDailyReportScheduler();
    startDailyReportScheduler();

    expect(scheduleMock).toHaveBeenCalledTimes(1);
    vi.doUnmock("node-cron");
  });

  it("a failure here does not affect unrelated scheduler module state", async () => {
    pyClientGet.mockRejectedValue(new Error("boom"));
    const { runDailyReportTickNow } = await import("../src/services/dailyReportScheduler");
    const { getSchedulerStatus } = await import("../src/services/scheduler");

    const before = JSON.stringify(getSchedulerStatus());
    await runDailyReportTickNow();
    const after = JSON.stringify(getSchedulerStatus());

    expect(after).toBe(before);
  });
});

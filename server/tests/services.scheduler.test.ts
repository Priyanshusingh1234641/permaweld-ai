import { beforeEach, describe, expect, it, vi } from "vitest";

// Phase 13, Track C — Priority A test #7. Exercises the Phase 10.1
// Kill-Switch gate via runJobNow() directly — never calls startScheduler()
// (which would register real cron jobs on real timers). pyClient is fully
// mocked; no real email is ever sent by this test file.

const pyClientPost = vi.fn();
const pyClientGet = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: pyClientGet },
}));

beforeEach(() => {
  vi.clearAllMocks();
  vi.resetModules();
  process.env.ALERT_TO_EMAIL = "md@example.com";
  delete process.env.REPORT_EMAIL_TO;
});

describe("scheduler Kill Switch gate (runJobNow)", () => {
  it("skips the job and never sends when the Kill Switch is active", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/kill-switch") return { active: true };
      throw new Error(`unexpected post to ${path}`);
    });
    const { runJobNow, getSchedulerStatus } = await import("../src/services/scheduler");

    const ran = await runJobNow("dailyAlertCheck");
    expect(ran).toBe(true);
    expect(pyClientPost).toHaveBeenCalledWith("/agent-core/operations/kill-switch", { role: "md" });
    expect(pyClientPost).not.toHaveBeenCalledWith("/notifications/send-email", expect.anything());
    expect(getSchedulerStatus().status.dailyAlertCheck.lastResult).toBe("skipped");
  });

  it("runs the job normally when the Kill Switch is inactive", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/kill-switch") return { active: false };
      if (path === "/notifications/send-email") return { success: true };
      throw new Error(`unexpected post to ${path}`);
    });
    pyClientGet.mockResolvedValue({ critical_count: 2, high_count: 1, groups: { a: [{ priority: "HIGH", message: "test" }] } });
    const { runJobNow, getSchedulerStatus } = await import("../src/services/scheduler");

    await runJobNow("dailyAlertCheck");
    expect(pyClientPost).toHaveBeenCalledWith(
      "/notifications/send-email",
      expect.objectContaining({ to_emails: ["md@example.com"] })
    );
    expect(getSchedulerStatus().status.dailyAlertCheck.lastResult).toBe("success");
  });

  it("does not send when there are zero critical/high alerts, even with the Kill Switch inactive", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/kill-switch") return { active: false };
      throw new Error(`unexpected post to ${path}`);
    });
    pyClientGet.mockResolvedValue({ critical_count: 0, high_count: 0, groups: {} });
    const { runJobNow, getSchedulerStatus } = await import("../src/services/scheduler");

    await runJobNow("dailyAlertCheck");
    expect(pyClientPost).not.toHaveBeenCalledWith("/notifications/send-email", expect.anything());
    expect(getSchedulerStatus().status.dailyAlertCheck.lastResult).toBe("success");
  });

  it("fails open (still runs the job) if the Kill Switch status check itself errors", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/kill-switch") throw new Error("FastAPI unreachable");
      if (path === "/notifications/send-email") return { success: true };
      throw new Error(`unexpected post to ${path}`);
    });
    pyClientGet.mockResolvedValue({ critical_count: 1, high_count: 0, groups: {} });
    const { runJobNow, getSchedulerStatus } = await import("../src/services/scheduler");

    await runJobNow("dailyAlertCheck");
    expect(pyClientPost).toHaveBeenCalledWith("/notifications/send-email", expect.anything());
    expect(getSchedulerStatus().status.dailyAlertCheck.lastResult).toBe("success");
  });

  it("returns false for an unknown job name without throwing", async () => {
    const { runJobNow } = await import("../src/services/scheduler");
    const ran = await runJobNow("not_a_real_job");
    expect(ran).toBe(false);
  });

  // Phase 64 — per-automation enable/disable, overlap protection, run history.
  it("skips a disabled job (checked before the Kill Switch), never sending", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: { "core.dailyAlertCheck": { enabled: false } } };
      throw new Error(`unexpected post to ${path}`); // kill-switch/send must never be reached
    });
    const { runJobNow, getSchedulerStatus } = await import("../src/services/scheduler");

    await runJobNow("dailyAlertCheck");
    expect(getSchedulerStatus().status.dailyAlertCheck.lastResult).toBe("skipped");
    expect(getSchedulerStatus().status.dailyAlertCheck.lastReason).toBe("disabled via Automation Center");
  });

  it("disabling one job never affects another job's own enabled state", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: { "core.dailyAlertCheck": { enabled: false }, "core.eveningSummary": { enabled: true } } };
      if (path === "/agent-core/operations/kill-switch") return { active: false };
      throw new Error(`unexpected post to ${path}`);
    });
    pyClientGet.mockResolvedValue({ critical_count: 0, high_count: 0, groups: {} });
    const { runJobNow, getSchedulerStatus } = await import("../src/services/scheduler");

    await runJobNow("dailyAlertCheck");
    await runJobNow("eveningSummary");

    expect(getSchedulerStatus().status.dailyAlertCheck.lastResult).toBe("skipped");
    expect(getSchedulerStatus().status.eveningSummary.lastResult).not.toBe("skipped");
  });

  it("a second overlapping run of the SAME job is skipped; a different job is unaffected", async () => {
    const pendingKillSwitchResolvers: Array<(v: unknown) => void> = [];
    pyClientPost.mockImplementation((path: string) => {
      if (path === "/agent-core/operations/automation-config") return Promise.resolve({ jobs: {} });
      if (path === "/agent-core/operations/kill-switch") return new Promise((resolve) => pendingKillSwitchResolvers.push(resolve));
      return Promise.resolve({ success: true });
    });
    pyClientGet.mockResolvedValue({ critical_count: 0, high_count: 0, groups: {} });
    const { runJobNow, getSchedulerStatus } = await import("../src/services/scheduler");

    const firstRun = runJobNow("dailyAlertCheck");
    while (pendingKillSwitchResolvers.length < 1) await new Promise((r) => setTimeout(r, 0));
    const secondRun = runJobNow("dailyAlertCheck"); // same job, overlapping — must be skipped, never reaches kill-switch
    const thirdRun = runJobNow("autoStockReport"); // different job — must proceed independently, reaches its own kill-switch call
    while (pendingKillSwitchResolvers.length < 2) await new Promise((r) => setTimeout(r, 0));
    pendingKillSwitchResolvers.forEach((resolve) => resolve({ active: false }));
    await Promise.all([firstRun, secondRun, thirdRun]);

    const killSwitchCalls = pyClientPost.mock.calls.filter((c) => c[0] === "/agent-core/operations/kill-switch");
    expect(killSwitchCalls).toHaveLength(2); // one for dailyAlertCheck, one for autoStockReport — never a 3rd for the overlapping call
    expect(getSchedulerStatus().status.dailyAlertCheck.lastResult).not.toBe(null);
    expect(getSchedulerStatus().status.autoStockReport.lastResult).not.toBe(null);
  });

  it("run history accumulates per job, newest first", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: {} };
      if (path === "/agent-core/operations/kill-switch") return { active: false };
      return { success: true };
    });
    pyClientGet.mockResolvedValue({ critical_count: 0, high_count: 0, groups: {} });
    const { runJobNow, getSchedulerStatus } = await import("../src/services/scheduler");

    await runJobNow("dailyAlertCheck");
    await runJobNow("dailyAlertCheck");

    const { history } = getSchedulerStatus().status.dailyAlertCheck;
    expect(history.length).toBeGreaterThanOrEqual(2);
    expect(history[0].result).toBe("success");
  });
});

// Owner request, 2026-11-20 — "Evening Summary: show data-as-of next to
// each figure." Reuses the EXISTING /data-accuracy/report endpoint
// (already cached — a plain file read, never a live Tally fan-out).
describe("eveningSummary data-as-of disclosure", () => {
  it("includes the real Tally/stock-manager as-of dates next to each figure", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: {} };
      if (path === "/agent-core/operations/kill-switch") return { active: false };
      if (path === "/notifications/send-email") return { success: true };
      throw new Error(`unexpected post to ${path}`);
    });
    pyClientGet.mockImplementation(async (path: string) => {
      if (path === "/sales/years") return { years: ["2025-26", "2026-27"] };
      if (path === "/overview") return { total_revenue: 1000000, total_clients: 10, total_outstanding: 500000, out_of_stock: 3, pending_invoices: 5 };
      if (path === "/data-accuracy/report") return { tally_data_as_of: "2026-10-09", stock_manager_report_vs_tally: { report_date: "2026-11-20" } };
      throw new Error(`unexpected get ${path}`);
    });
    const { runJobNow } = await import("../src/services/scheduler");

    await runJobNow("eveningSummary");

    const call = pyClientPost.mock.calls.find((c) => c[0] === "/notifications/send-email");
    expect(call).toBeDefined();
    const body = (call as unknown as [string, { body_text: string }])[1].body_text;
    expect(body).toContain("Total Revenue (2026-27): Rs 10,00,000 (Tally data as of 2026-10-09)");
    expect(body).toContain("Total Outstanding: Rs 5,00,000 (Tally data as of 2026-10-09)");
    expect(body).toContain("Out of Stock: 3 products (stock report: 2026-11-20)");
    expect(body).toContain("Pending Invoices: 5 (Tally data as of 2026-10-09)");
  });

  it("never blocks the real send when the freshness lookup itself fails", async () => {
    pyClientPost.mockImplementation(async (path: string) => {
      if (path === "/agent-core/operations/automation-config") return { jobs: {} };
      if (path === "/agent-core/operations/kill-switch") return { active: false };
      if (path === "/notifications/send-email") return { success: true };
      throw new Error(`unexpected post to ${path}`);
    });
    pyClientGet.mockImplementation(async (path: string) => {
      if (path === "/sales/years") return { years: ["2026-27"] };
      if (path === "/overview") return { total_revenue: 1000000, total_clients: 10, total_outstanding: 500000, out_of_stock: 3, pending_invoices: 5 };
      if (path === "/data-accuracy/report") throw new Error("FastAPI unreachable");
      throw new Error(`unexpected get ${path}`);
    });
    const { runJobNow } = await import("../src/services/scheduler");

    await runJobNow("eveningSummary");

    const call = pyClientPost.mock.calls.find((c) => c[0] === "/notifications/send-email");
    expect(call).toBeDefined();
    const body = (call as unknown as [string, { body_text: string }])[1].body_text;
    expect(body).toContain("Total Revenue (2026-27): Rs 10,00,000");
    expect(body).not.toContain("Tally data as of");
    expect(body).not.toContain("stock report:");
  });
});

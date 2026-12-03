import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Production Readiness Remediation — PRODUCTION_READINESS_AUDIT.md R1.
// scheduler.routes.ts's POST /run/:job previously had no try/catch and no
// `next` parameter — a thrown/rejected runJobNow() would become an
// unhandled rejection. This mounts the REAL router + REAL errorHandler
// (same pattern every other routes.*.test.ts in this suite already uses)
// with runJobNow mocked, so a thrown error is provably routed through
// errorHandler (a clean 500) rather than crashing the test process.

const getSchedulerStatus = vi.fn();
const runJobNow = vi.fn();

vi.mock("../src/services/scheduler", () => ({
  getSchedulerStatus: (...args: unknown[]) => getSchedulerStatus(...args),
  runJobNow: (...args: unknown[]) => runJobNow(...args),
}));

// Phase 63 — GET /status/all aggregates all 8 registered schedulers (the
// 3 above plus these 5, whose own getXSchedulerStatus() functions were
// real and correct but never imported by any route before this phase —
// see that route's own comment in scheduler.routes.ts).
const getSnapshotSchedulerStatus = vi.fn();
const getTallyIngestionSchedulerStatus = vi.fn();
const getStockMasterSyncSchedulerStatus = vi.fn();
const getMasterDataSyncSchedulerStatus = vi.fn();
const getAlertObservationSchedulerStatus = vi.fn();
const getDataIngestionSchedulerStatus = vi.fn();
const getDailyReportSchedulerStatus = vi.fn();
const getQuotationFollowupSchedulerStatus = vi.fn();
const getCollectionFollowupSchedulerStatus = vi.fn();
const getStockManagerEmailFetchSchedulerStatus = vi.fn();
const getTenderDeadlineReminderSchedulerStatus = vi.fn();
const getMorningBriefingSchedulerStatus = vi.fn();
const getBusinessReportDigestSchedulerStatus = vi.fn();

// Phase 64 — POST /run-job/:key exposes every scheduler's own runXJobNow(),
// previously only reachable for the 3 "core" jobs via the pre-existing
// /run/:job above.
const runSnapshotJobNow = vi.fn();
const runTallyIngestionJobNow = vi.fn();
const runStockMasterSyncJobNow = vi.fn();
const runMasterDataSyncJobNow = vi.fn();
const runObservationJobNow = vi.fn();
const runDataIngestionJobNow = vi.fn();
const runDailyReportTickNow = vi.fn();
const runQuotationFollowUpSweepNow = vi.fn();
const runCollectionFollowUpSweepNow = vi.fn();
const runStockManagerEmailFetchJobNow = vi.fn();
const runTenderDeadlineReminderSweepNow = vi.fn();
const runMorningBriefingJobNow = vi.fn();
const runBusinessReportDigestJobNow = vi.fn();

vi.mock("../src/services/snapshotScheduler", () => ({
  getSnapshotSchedulerStatus: (...a: unknown[]) => getSnapshotSchedulerStatus(...a),
  runSnapshotJobNow: (...a: unknown[]) => runSnapshotJobNow(...a),
}));
vi.mock("../src/services/tallyIngestionScheduler", () => ({
  getTallyIngestionSchedulerStatus: (...a: unknown[]) => getTallyIngestionSchedulerStatus(...a),
  runTallyIngestionJobNow: (...a: unknown[]) => runTallyIngestionJobNow(...a),
}));
vi.mock("../src/services/stockMasterSyncScheduler", () => ({
  getStockMasterSyncSchedulerStatus: (...a: unknown[]) => getStockMasterSyncSchedulerStatus(...a),
  runStockMasterSyncJobNow: (...a: unknown[]) => runStockMasterSyncJobNow(...a),
}));
vi.mock("../src/services/masterDataSyncScheduler", () => ({
  getMasterDataSyncSchedulerStatus: (...a: unknown[]) => getMasterDataSyncSchedulerStatus(...a),
  runMasterDataSyncJobNow: (...a: unknown[]) => runMasterDataSyncJobNow(...a),
}));
vi.mock("../src/services/alertObservationScheduler", () => ({
  getAlertObservationSchedulerStatus: (...a: unknown[]) => getAlertObservationSchedulerStatus(...a),
  runObservationJobNow: (...a: unknown[]) => runObservationJobNow(...a),
}));
vi.mock("../src/services/dataIngestionScheduler", () => ({
  getDataIngestionSchedulerStatus: (...a: unknown[]) => getDataIngestionSchedulerStatus(...a),
  runDataIngestionJobNow: (...a: unknown[]) => runDataIngestionJobNow(...a),
}));
vi.mock("../src/services/dailyReportScheduler", () => ({
  getDailyReportSchedulerStatus: (...a: unknown[]) => getDailyReportSchedulerStatus(...a),
  runDailyReportTickNow: (...a: unknown[]) => runDailyReportTickNow(...a),
}));
vi.mock("../src/services/quotationFollowupScheduler", () => ({
  getQuotationFollowupSchedulerStatus: (...a: unknown[]) => getQuotationFollowupSchedulerStatus(...a),
  runQuotationFollowUpSweepNow: (...a: unknown[]) => runQuotationFollowUpSweepNow(...a),
}));
vi.mock("../src/services/collectionFollowupScheduler", () => ({
  getCollectionFollowupSchedulerStatus: (...a: unknown[]) => getCollectionFollowupSchedulerStatus(...a),
  runCollectionFollowUpSweepNow: (...a: unknown[]) => runCollectionFollowUpSweepNow(...a),
}));
vi.mock("../src/services/stockManagerEmailFetchScheduler", () => ({
  getStockManagerEmailFetchSchedulerStatus: (...a: unknown[]) => getStockManagerEmailFetchSchedulerStatus(...a),
  runStockManagerEmailFetchJobNow: (...a: unknown[]) => runStockManagerEmailFetchJobNow(...a),
}));
vi.mock("../src/services/tenderDeadlineReminderScheduler", () => ({
  getTenderDeadlineReminderSchedulerStatus: (...a: unknown[]) => getTenderDeadlineReminderSchedulerStatus(...a),
  runTenderDeadlineReminderSweepNow: (...a: unknown[]) => runTenderDeadlineReminderSweepNow(...a),
}));
vi.mock("../src/services/morningBriefingScheduler", () => ({
  getMorningBriefingSchedulerStatus: (...a: unknown[]) => getMorningBriefingSchedulerStatus(...a),
  runMorningBriefingJobNow: (...a: unknown[]) => runMorningBriefingJobNow(...a),
}));
vi.mock("../src/services/businessReportDigestScheduler", () => ({
  getBusinessReportDigestSchedulerStatus: (...a: unknown[]) => getBusinessReportDigestSchedulerStatus(...a),
  runBusinessReportDigestJobNow: (...a: unknown[]) => runBusinessReportDigestJobNow(...a),
}));

// MASTER TASK v4, Phase 8 — GET/POST/DELETE /schedules proxy directly to
// scheduleConfig.ts's own functions (no FastAPI round-trip), so these are
// mocked the same way every other scheduler status/run function above is.
const listSchedules = vi.fn();
const setScheduleOverride = vi.fn();
const clearScheduleOverride = vi.fn();
vi.mock("../src/config/scheduleConfig", () => ({
  listSchedules: (...a: unknown[]) => listSchedules(...a),
  setScheduleOverride: (...a: unknown[]) => setScheduleOverride(...a),
  clearScheduleOverride: (...a: unknown[]) => clearScheduleOverride(...a),
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/scheduler.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/scheduler", routes);
  app.use(errorHandler);
  return app;
}

describe("scheduler routes — md-only, with real error handling (Phase R1 fix)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/scheduler/status");
    expect(res.status).toBe(401);
  });

  it("returns 403 for a non-md role", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/scheduler/run/dailyAlertCheck").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(runJobNow).not.toHaveBeenCalled();
  });

  it("md running a real job returns ok", async () => {
    runJobNow.mockResolvedValue(true);
    const app = await makeApp();
    const res = await request(app).post("/api/scheduler/run/dailyAlertCheck").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body).toEqual({ status: "ok" });
    expect(runJobNow).toHaveBeenCalledWith("dailyAlertCheck");
  });

  it("an unknown job name returns a clean 400, not a crash", async () => {
    runJobNow.mockResolvedValue(false);
    const app = await makeApp();
    const res = await request(app).post("/api/scheduler/run/notARealJob").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(400);
    expect(res.body).toEqual({ error: "Unknown job" });
  });

  it("a rejected runJobNow() is caught and routed through errorHandler as a clean 500, never an unhandled rejection", async () => {
    runJobNow.mockRejectedValue(new Error("boom — job threw unexpectedly"));
    const app = await makeApp();
    const res = await request(app).post("/api/scheduler/run/dailyAlertCheck").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(500);
    expect(res.body).toEqual({ error: "boom — job threw unexpectedly" });
  });

  it("md can view scheduler status", async () => {
    getSchedulerStatus.mockReturnValue({ dailyAlertCheck: { lastRun: null } });
    const app = await makeApp();
    const res = await request(app).get("/api/scheduler/status").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body).toEqual({ dailyAlertCheck: { lastRun: null } });
  });
});

// Phase 63 — GET /status/all: closes a real audit finding. 5 of the 8
// registered cron schedulers had a correct, working getXSchedulerStatus()
// function that no route ever imported — real status, invisible to the
// Automation Center. This endpoint is purely additive aggregation; no new
// scheduler, no new store.
describe("GET /api/scheduler/status/all — all 13 schedulers, md-only", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/scheduler/status/all");
    expect(res.status).toBe(401);
  });

  it("returns 403 for a non-md role", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/scheduler/status/all").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
  });

  it("flattens the 3-job core scheduler into 3 separate entries and includes all 5 previously-orphaned ones", async () => {
    getSchedulerStatus.mockReturnValue({
      schedule: { dailyAlertCheck: "0 9 * * *", eveningSummary: "0 18 * * *", autoStockReport: "0 8 * * 1" },
      status: {
        dailyAlertCheck: { lastRun: "2026-10-01T09:00:00.000Z", lastResult: "success" },
        eveningSummary: { lastRun: null, lastResult: null },
        autoStockReport: { lastRun: null, lastResult: null },
      },
    });
    getSnapshotSchedulerStatus.mockReturnValue({ schedule: "0 7 * * *", status: { lastRun: null, lastResult: null } });
    getTallyIngestionSchedulerStatus.mockReturnValue({ schedule: "*/30 * * * *", status: { lastRun: null, lastResult: null } });
    getStockMasterSyncSchedulerStatus.mockReturnValue({ schedule: "0 6 * * *", status: { lastRun: null, lastResult: null } });
    getMasterDataSyncSchedulerStatus.mockReturnValue({ schedule: "35 10 * * *", status: { lastRun: null, lastResult: null } });
    getAlertObservationSchedulerStatus.mockReturnValue({ schedule: "0 * * * *", status: { lastRun: "2026-10-01T10:00:00.000Z", lastResult: "success", lastSummary: { new: [], reactivated: [], resolved: [], total_active: 0, total_observed: 0, critical_notification_sent: false } } });
    getDataIngestionSchedulerStatus.mockReturnValue({ schedule: "*/15 * * * *", status: { lastRun: null, lastResult: null } });
    getDailyReportSchedulerStatus.mockReturnValue({ schedule: "0 7 * * *", status: { lastRun: null, lastResult: null } });
    getMorningBriefingSchedulerStatus.mockReturnValue({ schedule: "30 8 * * *", status: { lastRun: null, lastResult: null } });
    getBusinessReportDigestSchedulerStatus.mockReturnValue({ schedule: "0 19 * * 1-6", status: { lastRun: null, lastResult: null } });
    getQuotationFollowupSchedulerStatus.mockReturnValue({ schedule: "0 * * * *", status: { lastRun: null, lastResult: null } });
    getCollectionFollowupSchedulerStatus.mockReturnValue({ schedule: "15 * * * *", status: { lastRun: null, lastResult: null } });
    getStockManagerEmailFetchSchedulerStatus.mockReturnValue({ schedule: "30 10 * * 1-6 (retry 30 12 * * 1-6)", status: { lastRun: null, lastResult: null } });
    getTenderDeadlineReminderSchedulerStatus.mockReturnValue({ schedule: "15 9 * * *", status: { lastRun: null, lastResult: null } });

    const app = await makeApp();
    const res = await request(app).get("/api/scheduler/status/all").set("Authorization", `Bearer ${tokenFor("md")}`);

    expect(res.status).toBe(200);
    const keys = res.body.jobs.map((j: { key: string }) => j.key);
    expect(keys).toEqual([
      "core.dailyAlertCheck",
      "core.eveningSummary",
      "core.autoStockReport",
      "snapshot",
      "tallyIngestion",
      "stockMasterSync",
      "masterDataSync",
      "alertObservation",
      "dataIngestion",
      "dailyReport",
      "morningBriefing",
      "businessReportDigest",
      "quotationFollowup",
      "collectionFollowup",
      "stockManagerEmailFetch",
      "tenderDeadlineReminder",
    ]);
    expect(res.body.jobs).toHaveLength(16); // 3 flattened core jobs + 13 single-job schedulers

    const core1 = res.body.jobs.find((j: { key: string }) => j.key === "core.dailyAlertCheck");
    expect(core1.schedule).toBe("0 9 * * *");
    expect(core1.status).toEqual({ lastRun: "2026-10-01T09:00:00.000Z", lastResult: "success" });

    const alertObs = res.body.jobs.find((j: { key: string }) => j.key === "alertObservation");
    expect(alertObs.status.lastSummary.total_active).toBe(0); // domain-specific extra field preserved, not forced into a lossy common shape
  });
});

// Phase 64 — POST /run-job/:key, md-only, covering all 8 jobs (not just
// the 3 the pre-existing /run/:job already handled).
describe("POST /api/scheduler/run-job/:key — manual run for all 13 schedulers, md-only", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/scheduler/run-job/collectionFollowup");
    expect(res.status).toBe(401);
  });

  it("returns 403 for a non-md role", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/scheduler/run-job/collectionFollowup").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(runCollectionFollowUpSweepNow).not.toHaveBeenCalled();
  });

  it("returns a clean 400 (not a crash) for an unknown job key", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/scheduler/run-job/not-a-real-job").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(400);
    expect(res.body).toEqual({ error: "Unknown job key" });
  });

  it.each([
    ["core.dailyAlertCheck", () => runJobNow],
    ["core.eveningSummary", () => runJobNow],
    ["core.autoStockReport", () => runJobNow],
    ["snapshot", () => runSnapshotJobNow],
    ["tallyIngestion", () => runTallyIngestionJobNow],
    ["stockMasterSync", () => runStockMasterSyncJobNow],
    ["masterDataSync", () => runMasterDataSyncJobNow],
    ["alertObservation", () => runObservationJobNow],
    ["dataIngestion", () => runDataIngestionJobNow],
    ["dailyReport", () => runDailyReportTickNow],
    ["morningBriefing", () => runMorningBriefingJobNow],
    ["businessReportDigest", () => runBusinessReportDigestJobNow],
    ["quotationFollowup", () => runQuotationFollowUpSweepNow],
    ["collectionFollowup", () => runCollectionFollowUpSweepNow],
    ["stockManagerEmailFetch", () => runStockManagerEmailFetchJobNow],
    ["tenderDeadlineReminder", () => runTenderDeadlineReminderSweepNow],
  ])("md triggering '%s' calls the real underlying run-now function and returns ok", async (key, getFn) => {
    runJobNow.mockResolvedValue(true);
    const fn = getFn();
    fn.mockResolvedValue(undefined);
    const app = await makeApp();

    const res = await request(app).post(`/api/scheduler/run-job/${key}`).set("Authorization", `Bearer ${tokenFor("md")}`);

    expect(res.status).toBe(200);
    expect(res.body).toEqual({ status: "ok" });
    expect(fn).toHaveBeenCalled();
  });

  it("a rejected run function is routed through errorHandler as a clean 500, never an unhandled rejection", async () => {
    runCollectionFollowUpSweepNow.mockRejectedValue(new Error("boom — sweep threw unexpectedly"));
    const app = await makeApp();

    const res = await request(app).post("/api/scheduler/run-job/collectionFollowup").set("Authorization", `Bearer ${tokenFor("md")}`);

    expect(res.status).toBe(500);
    expect(res.body).toEqual({ error: "boom — sweep threw unexpectedly" });
  });
});

// MASTER TASK v4, Phase 8 — centralized schedule config, md-only read/write.
describe("GET/POST/DELETE /api/scheduler/schedules — centralized schedule config, md-only", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/scheduler/schedules");
    expect(res.status).toBe(401);
  });

  it("returns 403 for a non-md role on all 3 routes", async () => {
    const app = await makeApp();
    const token = `Bearer ${tokenFor("desk1")}`;
    expect((await request(app).get("/api/scheduler/schedules").set("Authorization", token)).status).toBe(403);
    expect((await request(app).post("/api/scheduler/schedules/morningBriefing").set("Authorization", token).send({ cron: "0 9 * * *" })).status).toBe(403);
    expect((await request(app).delete("/api/scheduler/schedules/morningBriefing").set("Authorization", token)).status).toBe(403);
    expect(setScheduleOverride).not.toHaveBeenCalled();
    expect(clearScheduleOverride).not.toHaveBeenCalled();
  });

  it("md can list every schedule with its default/override/effective cron", async () => {
    listSchedules.mockReturnValue([{ jobKey: "morningBriefing", defaultCron: "30 8 * * *", overrideCron: null, effectiveCron: "30 8 * * *" }]);
    const app = await makeApp();
    const res = await request(app).get("/api/scheduler/schedules").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body).toEqual({ schedules: [{ jobKey: "morningBriefing", defaultCron: "30 8 * * *", overrideCron: null, effectiveCron: "30 8 * * *" }] });
  });

  it("md setting a valid override calls setScheduleOverride and flags a restart is required", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/scheduler/schedules/morningBriefing")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ cron: "0 9 * * *" });
    expect(res.status).toBe(200);
    expect(res.body).toEqual({ status: "ok", restartRequired: true });
    expect(setScheduleOverride).toHaveBeenCalledWith("morningBriefing", "0 9 * * *");
  });

  it("a rejected setScheduleOverride (invalid cron / unknown key) returns a clean 400, not a crash", async () => {
    setScheduleOverride.mockImplementation(() => {
      throw new Error("not a valid cron expression");
    });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/scheduler/schedules/morningBriefing")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ cron: "not a cron expression" });
    expect(res.status).toBe(400);
    expect(res.body).toEqual({ error: "not a valid cron expression" });
  });

  it("rejects a missing cron body with a validation error, never reaching setScheduleOverride", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/scheduler/schedules/morningBriefing").set("Authorization", `Bearer ${tokenFor("md")}`).send({});
    expect(res.status).toBe(400);
    expect(setScheduleOverride).not.toHaveBeenCalled();
  });

  it("md clearing an override calls clearScheduleOverride and flags a restart is required", async () => {
    const app = await makeApp();
    const res = await request(app).delete("/api/scheduler/schedules/morningBriefing").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body).toEqual({ status: "ok", restartRequired: true });
    expect(clearScheduleOverride).toHaveBeenCalledWith("morningBriefing");
  });
});

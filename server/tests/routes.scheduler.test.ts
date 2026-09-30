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

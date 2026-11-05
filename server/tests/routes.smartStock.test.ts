import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// MASTER TASK v3, Part 4 — Smart Stock Calculator.
// Mounts the REAL router with pyClient mocked — no real FastAPI call.

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: (...args: unknown[]) => pyClientGet(...args), post: (...args: unknown[]) => pyClientPost(...args) },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/smartStock.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/smart-stock", routes);
  app.use(errorHandler);
  return app;
}

describe("Smart Stock routes — md/desk4 only (MASTER TASK v3, Part 4)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({ status: "OK", items: [] });
    pyClientPost.mockResolvedValue({ status: "OK", queued: [] });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/smart-stock/report");
    expect(res.status).toBe(401);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 403 for a non-md/desk4 role (e.g. desk1)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/smart-stock/report").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("md can fetch the report", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/smart-stock/report").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientGet).toHaveBeenCalledWith("/smart-stock/report", { role: "md" });
  });

  it("desk4 can fetch the report too", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/smart-stock/report").set("Authorization", `Bearer ${tokenFor("desk4")}`);
    expect(res.status).toBe(200);
    expect(pyClientGet).toHaveBeenCalledWith("/smart-stock/report", { role: "desk4" });
  });

  it("md can trigger check-alerts", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/smart-stock/check-alerts").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/smart-stock/check-alerts?role=md", {});
  });

  it("desk1 cannot trigger check-alerts", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/smart-stock/check-alerts").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("a real error from FastAPI is forwarded, not flattened to 500", async () => {
    pyClientGet.mockRejectedValue(
      Object.assign(new Error("Request failed with status code 403"), {
        response: { status: 403, data: { detail: "role 'desk1' is not permitted" } },
      })
    );
    const app = await makeApp();
    const res = await request(app).get("/api/smart-stock/report").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(403);
    expect(res.body.detail).toBe("role 'desk1' is not permitted");
  });
});

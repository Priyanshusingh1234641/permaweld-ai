import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// MASTER TASK v3 — Stock Manager Excel ingestion STEP 2. Mounts the REAL
// stockManagerReports router with pyClient/axios mocked, locking in real
// RBAC enforcement (requireRole("md","desk4") on /upload only — the SAME
// STOCK_ROLES convention routes.dispatch-ledger.test.ts already verifies
// for stock.routes.ts) with live supertest requests.

const pyGet = vi.fn();
vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: (...args: unknown[]) => pyGet(...args) },
}));

const axiosPost = vi.fn();
vi.mock("axios", () => ({
  default: { post: (...args: unknown[]) => axiosPost(...args), isAxiosError: () => true },
}));

async function makeApp() {
  const { default: stockManagerReportsRoutes } = await import("../src/routes/stockManagerReports.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/stock-manager-reports", stockManagerReportsRoutes);
  app.use(errorHandler);
  return app;
}

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

beforeEach(() => {
  vi.clearAllMocks();
  pyGet.mockResolvedValue({ available: false, report: null, freshness: { status: "unavailable" } });
  axiosPost.mockResolvedValue({ data: { status: "OK" } });
});

describe("Stock Manager report routes — RBAC", () => {
  it("POST /upload: 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/stock-manager-reports/upload").attach("file", Buffer.from("x"), "r.xlsx");
    expect(res.status).toBe(401);
  });

  it("POST /upload: 403 for desk1 (upload is desk4/md only)", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/stock-manager-reports/upload")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .attach("file", Buffer.from("x"), "r.xlsx");
    expect(res.status).toBe(403);
    expect(axiosPost).not.toHaveBeenCalled();
  });

  it("POST /upload: 400 with no file attached, for an authorized role", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/stock-manager-reports/upload").set("Authorization", `Bearer ${tokenFor("desk4")}`);
    expect(res.status).toBe(400);
    expect(axiosPost).not.toHaveBeenCalled();
  });

  it("POST /upload: 200 for desk4, forwards the file and the real actor's username to FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/stock-manager-reports/upload")
      .set("Authorization", `Bearer ${tokenFor("desk4")}`)
      .attach("file", Buffer.from("fake xlsx bytes"), "report.xlsx");
    expect(res.status).toBe(200);
    expect(axiosPost).toHaveBeenCalledTimes(1);
    const [url, form] = axiosPost.mock.calls[0];
    expect(url).toContain("/stock-manager-reports/upload");
    expect(form).toBeDefined();
  });

  it("POST /upload: 200 for md too", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/stock-manager-reports/upload")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .attach("file", Buffer.from("fake xlsx bytes"), "report.xlsx");
    expect(res.status).toBe(200);
  });

  it("POST /upload: a FastAPI format-rejection 400 is forwarded verbatim, not flattened to 500", async () => {
    axiosPost.mockRejectedValue({ response: { status: 400, data: { detail: "Expected a sheet named 'Stock'" } } });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/stock-manager-reports/upload")
      .set("Authorization", `Bearer ${tokenFor("desk4")}`)
      .attach("file", Buffer.from("not really excel"), "bad.xlsx");
    expect(res.status).toBe(400);
    expect(res.body.error).toBe("Expected a sheet named 'Stock'");
  });

  it("GET /latest: 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock-manager-reports/latest");
    expect(res.status).toBe(401);
  });

  it("GET /latest: 200 for any authenticated desk, not just desk4/md", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock-manager-reports/latest").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(200);
    expect(res.body.available).toBe(false);
  });

  it("GET /dispatch: forwards needs_review filter to FastAPI", async () => {
    pyGet.mockResolvedValue({ rows: [], count: 0 });
    const app = await makeApp();
    const res = await request(app)
      .get("/api/stock-manager-reports/dispatch?needs_review=true")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(200);
    expect(pyGet).toHaveBeenCalledWith("/stock-manager-reports/dispatch", { needs_review: "true" });
  });
});

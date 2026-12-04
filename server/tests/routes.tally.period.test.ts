import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";
import { resetCache } from "../src/services/cache";

// Added 2026-12-04 (global period selector) — overview/sales/purchases
// now forward from_date/to_date to FastAPI and key their cache by period
// (cachedPeriodGet() in tally.routes.ts) — the real, pre-existing
// cachedGet() helper hardcoded ONE shared key and never forwarded query
// params at all, which would have silently served one period's cached
// response for every other period's request. Mounts the REAL tally
// router with pyClient mocked — no real FastAPI call.

const pyClientGet = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: pyClientGet, post: vi.fn() },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: tallyRoutes } = await import("../src/routes/tally.routes");
  const app = express();
  app.use(express.json());
  app.use("/api/tally", tallyRoutes);
  return app;
}

describe("GET /api/tally/sales — period passthrough", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetCache();
  });

  it("forwards from_date/to_date to FastAPI", async () => {
    pyClientGet.mockResolvedValue({ total_revenue: 100, period: { from: "2026-04-01", to: "2026-04-30" } });
    const app = await makeApp();

    const res = await request(app)
      .get("/api/tally/sales?from_date=2026-04-01&to_date=2026-04-30")
      .set("Authorization", `Bearer ${tokenFor("md")}`);

    expect(res.status).toBe(200);
    expect(pyClientGet).toHaveBeenCalledWith("/tally/sales", { from_date: "2026-04-01", to_date: "2026-04-30" });
  });

  it("omitting the period keeps the original full-history call unchanged", async () => {
    pyClientGet.mockResolvedValue({ total_revenue: 999, period: { from: null, to: null } });
    const app = await makeApp();

    await request(app).get("/api/tally/sales").set("Authorization", `Bearer ${tokenFor("md")}`);

    expect(pyClientGet).toHaveBeenCalledWith("/tally/sales", { from_date: undefined, to_date: undefined });
  });

  it("two DIFFERENT periods never share a cached response", async () => {
    pyClientGet.mockImplementation((_path: string, params: { from_date?: string }) =>
      Promise.resolve({ total_revenue: params.from_date === "2026-04-01" ? 100 : 200 })
    );
    const app = await makeApp();

    const res1 = await request(app).get("/api/tally/sales?from_date=2026-04-01&to_date=2026-04-30").set("Authorization", `Bearer ${tokenFor("md")}`);
    const res2 = await request(app).get("/api/tally/sales?from_date=2026-05-01&to_date=2026-05-31").set("Authorization", `Bearer ${tokenFor("md")}`);

    expect(res1.body.total_revenue).toBe(100);
    expect(res2.body.total_revenue).toBe(200);
    expect(pyClientGet).toHaveBeenCalledTimes(2);
  });

  it("rejects a malformed date, never silently passing it through", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/tally/sales?from_date=not-a-date").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(400);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/tally/sales");
    expect(res.status).toBe(401);
  });

  it("returns 403 for a role outside md (tally.routes.ts is md-only)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/tally/sales").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
  });
});

describe("GET /api/tally/purchases and /api/tally/overview — same period passthrough", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetCache();
  });

  it("/purchases forwards from_date/to_date", async () => {
    pyClientGet.mockResolvedValue({ total_purchases: 500 });
    const app = await makeApp();
    await request(app).get("/api/tally/purchases?from_date=2026-04-01&to_date=2026-06-30").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(pyClientGet).toHaveBeenCalledWith("/tally/purchases", { from_date: "2026-04-01", to_date: "2026-06-30" });
  });

  it("/overview forwards from_date/to_date", async () => {
    pyClientGet.mockResolvedValue({ sales_summary: null });
    const app = await makeApp();
    await request(app).get("/api/tally/overview?from_date=2026-04-01&to_date=2026-06-30").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(pyClientGet).toHaveBeenCalledWith("/tally/overview", { from_date: "2026-04-01", to_date: "2026-06-30" });
  });
});

describe("GET /api/tally/stock and /api/tally/outstanding — no period, unchanged", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetCache();
  });

  it("/stock never forwards a period (point-in-time, not filterable)", async () => {
    pyClientGet.mockResolvedValue({ total_products: 10 });
    const app = await makeApp();
    await request(app).get("/api/tally/stock?from_date=2026-04-01").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(pyClientGet).toHaveBeenCalledWith("/tally/stock");
  });
});

import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 13, Track C — Priority A test #5. Mounts the REAL stock router
// (never imports src/index.ts — that file starts real cron schedulers and
// binds a real port as a side effect of import) into a throwaway Express
// app, with pyClient mocked so no real FastAPI call happens. Locks in the
// Phase 10.1 /dispatch-log authorization fix with automation instead of
// manual JWT curl checks.

vi.mock("../src/services/pyClient", () => ({
  pyClient: {
    get: vi.fn().mockResolvedValue({ rows: [] }),
    post: vi.fn().mockResolvedValue({ status: "ok" }),
  },
}));

vi.mock("../src/services/cache", () => ({
  getOrSet: vi.fn(async (_key: string, _ttl: number, loader: () => Promise<unknown>) => ({ value: await loader(), hit: false })),
  invalidate: vi.fn(),
}));

async function makeApp() {
  const { default: stockRoutes } = await import("../src/routes/stock.routes");
  const app = express();
  app.use(express.json());
  app.use("/api/stock", stockRoutes);
  return app;
}

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

describe("GET /api/stock/dispatch-log", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/dispatch-log");
    expect(res.status).toBe(401);
  });

  it("returns 403 for desk1 (not md/desk4)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/dispatch-log").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
  });

  it("returns 200 for desk4", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/dispatch-log").set("Authorization", `Bearer ${tokenFor("desk4")}`);
    expect(res.status).toBe(200);
  });

  it("returns 200 for md", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/dispatch-log").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
  });
});

describe("GET /api/stock/summary (unchanged — still open to every authenticated desk)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 200 for desk1 (real cross-desk need confirmed in Phase 10.1)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/summary").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(200);
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/summary");
    expect(res.status).toBe(401);
  });
});

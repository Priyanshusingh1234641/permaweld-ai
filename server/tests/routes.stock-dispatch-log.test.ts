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

const pyClientGet = vi.fn((path: string) => {
  if (path === "/stock/products/availability") return Promise.resolve({ products: [{ item: "Widget", qty: 12, unit: "Nos" }], reportDate: "2026-11-19" });
  if (path === "/stock/products") return Promise.resolve({ products: ["Widget"] });
  return Promise.resolve({ rows: [] });
});

vi.mock("../src/services/pyClient", () => ({
  pyClient: {
    get: pyClientGet,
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

// RBAC audit fix (2026-11-19, Fix 1) — the Phase 10.1 "open to every
// desk" rationale no longer holds (that caller, web/'s DataEntry.tsx, is
// gone; next-app's equivalent Stock In tab is md/desk4-only). /summary
// now matches /dispatch-log's own role gate exactly.
describe("GET /api/stock/summary (restricted to md/desk4 — Fix 1)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/summary");
    expect(res.status).toBe(401);
  });

  it("returns 403 for desk1 (no real caller, must not see total_value)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/summary").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
  });

  it("returns 403 for desk2", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/summary").set("Authorization", `Bearer ${tokenFor("desk2")}`);
    expect(res.status).toBe(403);
  });

  it("returns 403 for desk3", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/summary").set("Authorization", `Bearer ${tokenFor("desk3")}`);
    expect(res.status).toBe(403);
  });

  it("returns 200 for desk4", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/summary").set("Authorization", `Bearer ${tokenFor("desk4")}`);
    expect(res.status).toBe(200);
  });

  it("returns 200 for md", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/summary").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
  });
});

// RBAC audit fix (2026-11-19, Fix 1) — /products: desk3 has no real
// caller (blocked); desk1/desk2 keep the plain name list AND gain a
// quantity-only `availability` array (item/qty/unit, no value); md/desk4
// are byte-identical to before.
describe("GET /api/stock/products (Fix 1 — desk1/desk2 get availability, desk3 blocked)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 403 for desk3", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/products").set("Authorization", `Bearer ${tokenFor("desk3")}`);
    expect(res.status).toBe(403);
  });

  it("desk1 gets the plain product list plus a quantity-only availability array, never a value field", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/products").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(200);
    expect(res.body.products).toEqual(["Widget"]);
    expect(res.body.availability).toEqual([{ item: "Widget", qty: 12, unit: "Nos" }]);
    expect(res.body.reportDate).toBe("2026-11-19");
    expect(JSON.stringify(res.body)).not.toMatch(/value/i);
  });

  it("desk2 gets the same availability shape as desk1", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/products").set("Authorization", `Bearer ${tokenFor("desk2")}`);
    expect(res.status).toBe(200);
    expect(res.body.availability).toEqual([{ item: "Widget", qty: 12, unit: "Nos" }]);
  });

  it("md gets the plain product list only, no availability field, byte-identical to before this fix", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/products").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body).toEqual({ products: ["Widget"] });
  });

  it("desk4 gets the plain product list only, no availability field", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/stock/products").set("Authorization", `Bearer ${tokenFor("desk4")}`);
    expect(res.status).toBe(200);
    expect(res.body).toEqual({ products: ["Widget"] });
  });
});

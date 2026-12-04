import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";
import { resetCache } from "../src/services/cache";

// Added 2026-12-04 (global period selector) — the one freshness endpoint
// every page's shared badge calls, deliberately a SEPARATE router from
// tally.routes.ts (md-only) so desk-facing pages (sales is md+desk1,
// stock is md+desk1+desk2+desk4, etc.) can reach it too.

const pyClientGet = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: pyClientGet, post: vi.fn() },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: freshnessRoutes } = await import("../src/routes/freshness.routes");
  const app = express();
  app.use(express.json());
  app.use("/api/freshness", freshnessRoutes);
  return app;
}

describe("GET /api/freshness", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetCache();
  });

  it("proxies fastapi_service/routers/tally.py's /freshness and returns it unchanged", async () => {
    const freshness = { last_successful_sync_at: "2026-12-04T08:00:00+00:00", hours_since_last_successful_sync: 2.0, status: "fresh", company: "Permaweld Private Limited 2026-27" };
    pyClientGet.mockResolvedValue(freshness);
    const app = await makeApp();

    const res = await request(app).get("/api/freshness").set("Authorization", `Bearer ${tokenFor("md")}`);

    expect(res.status).toBe(200);
    expect(res.body).toEqual(freshness);
    expect(pyClientGet).toHaveBeenCalledWith("/tally/freshness");
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/freshness");
    expect(res.status).toBe(401);
  });

  // The whole point of this being a SEPARATE router from tally.routes.ts
  // (md-only) — every desk role must be able to reach the freshness
  // badge too, since it's shown on desk-facing pages like Sales/Stock.
  it.each(["md", "desk1", "desk2", "desk3", "desk4"])("role %s can reach it", async (role) => {
    pyClientGet.mockResolvedValue({ status: "fresh" });
    const app = await makeApp();
    const res = await request(app).get("/api/freshness").set("Authorization", `Bearer ${tokenFor(role)}`);
    expect(res.status).toBe(200);
  });
});

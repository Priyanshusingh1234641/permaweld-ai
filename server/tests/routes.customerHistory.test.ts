import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 28 — Canonical Customer History. Mounts the REAL router with
// pyClient mocked — no real FastAPI call, no real business data touched.

const pyClientGet = vi.fn().mockResolvedValue({ customer_key: null });

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: pyClientGet, post: vi.fn() },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: customerHistoryRoutes } = await import("../src/routes/customerHistory.routes");
  const app = express();
  app.use(express.json());
  app.use("/api/customer-history", customerHistoryRoutes);
  return app;
}

describe("GET /api/customer-history/:name/* — md-only", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({ customer_key: null });
  });

  for (const endpoint of ["profile", "timeline", "context"]) {
    it(`returns 401 with no token (${endpoint})`, async () => {
      const app = await makeApp();
      const res = await request(app).get(`/api/customer-history/Acme%20Industries/${endpoint}`);
      expect(res.status).toBe(401);
      expect(pyClientGet).not.toHaveBeenCalled();
    });

    it(`returns 403 for a non-md role, desk1 (${endpoint})`, async () => {
      const app = await makeApp();
      const res = await request(app)
        .get(`/api/customer-history/Acme%20Industries/${endpoint}`)
        .set("Authorization", `Bearer ${tokenFor("desk1")}`);
      expect(res.status).toBe(403);
      expect(pyClientGet).not.toHaveBeenCalled();
    });

    it(`returns 200 for md and proxies the real FastAPI response (${endpoint})`, async () => {
      pyClientGet.mockResolvedValue({ customer_key: "acme industries", ok: true });
      const app = await makeApp();
      const res = await request(app)
        .get(`/api/customer-history/Acme%20Industries/${endpoint}`)
        .set("Authorization", `Bearer ${tokenFor("md")}`);
      expect(res.status).toBe(200);
      expect(res.body.customer_key).toBe("acme industries");
      expect(pyClientGet).toHaveBeenCalledWith(`/customer-history/Acme%20Industries/${endpoint}`);
    });
  }
});

import { describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 13, Track C — Priority A test #6. Uses the REAL services/cache.ts
// (not mocked) to prove the actual role-scoping behavior the route's own
// comment warns about: "an un-scoped cache would otherwise serve one
// role's filtered response to a different role." Only pyClient is mocked,
// returning a distinct payload per role so a leak would be observable.

const pyClientGet = vi.fn(async (_path: string, params?: Record<string, unknown>) => ({
  critical_count: params?.role === "md" ? 99 : 1,
  role_echo: params?.role,
}));

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: pyClientGet },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: alertsRoutes } = await import("../src/routes/alerts.routes");
  const app = express();
  app.use(express.json());
  app.use("/api/alerts", alertsRoutes);
  return app;
}

describe("GET /api/alerts — role-scoped cache", () => {
  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/alerts");
    expect(res.status).toBe(401);
  });

  it("never serves one role's cached response to a different role", async () => {
    const app = await makeApp();

    const mdRes = await request(app).get("/api/alerts").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(mdRes.status).toBe(200);
    expect(mdRes.body.role_echo).toBe("md");
    expect(mdRes.body.critical_count).toBe(99);

    // A different role immediately after — if the cache key were not
    // role-scoped, this would incorrectly return md's cached response.
    const desk1Res = await request(app).get("/api/alerts").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(desk1Res.status).toBe(200);
    expect(desk1Res.body.role_echo).toBe("desk1");
    expect(desk1Res.body.critical_count).toBe(1);

    // pyClient.get must have been called once per distinct role — a real
    // cache hit for the SAME role should not re-call it a third time.
    const mdResAgain = await request(app).get("/api/alerts").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(mdResAgain.body.role_echo).toBe("md");
    expect(mdResAgain.body.critical_count).toBe(99);
    expect(pyClientGet).toHaveBeenCalledTimes(2); // once for md, once for desk1 — the second md call was a real cache hit
  });
});

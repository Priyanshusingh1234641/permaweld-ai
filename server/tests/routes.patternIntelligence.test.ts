import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 32 — Business & Customer Pattern Intelligence. Mounts the REAL
// patternIntelligence router with pyClient mocked — no real FastAPI call,
// no real business data touched.

const pyClientGet = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: pyClientGet, post: vi.fn() },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: patternIntelligenceRoutes } = await import("../src/routes/patternIntelligence.routes");
  const app = express();
  app.use(express.json());
  app.use("/api/pattern-intelligence", patternIntelligenceRoutes);
  return app;
}

describe("GET /api/pattern-intelligence — md-only", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({ status: "OK", patterns: [] });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/pattern-intelligence");
    expect(res.status).toBe(401);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 403 for a non-md role (desk1)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/pattern-intelligence").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 200 for md and proxies real patterns from FastAPI", async () => {
    pyClientGet.mockResolvedValue({
      status: "OK",
      patterns: [{ pattern_id: "pattern_x", pattern_type: "BUSINESS_SALES_TREND", status: "OBSERVED_CHANGE" }],
    });
    const app = await makeApp();
    const res = await request(app).get("/api/pattern-intelligence").set("Authorization", `Bearer ${tokenFor("md")}`);

    expect(res.status).toBe(200);
    expect(res.body.patterns).toHaveLength(1);
    expect(pyClientGet).toHaveBeenCalledWith("/pattern-intelligence");
  });
});

describe("GET /api/pattern-intelligence/customer/:canonicalCustomerId — md-only", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/pattern-intelligence/customer/cust_123");
    expect(res.status).toBe(401);
  });

  it("returns 403 for a non-md role", async () => {
    const app = await makeApp();
    const res = await request(app)
      .get("/api/pattern-intelligence/customer/cust_123")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
  });

  it("returns 200 for md, NOT_FOUND status for an unresolved id — never a fabricated pattern", async () => {
    pyClientGet.mockResolvedValue({ status: "NOT_FOUND", canonical_customer_id: "cust_unknown", patterns: [] });
    const app = await makeApp();
    const res = await request(app)
      .get("/api/pattern-intelligence/customer/cust_unknown")
      .set("Authorization", `Bearer ${tokenFor("md")}`);

    expect(res.status).toBe(200);
    expect(res.body.status).toBe("NOT_FOUND");
    expect(res.body.patterns).toEqual([]);
    expect(pyClientGet).toHaveBeenCalledWith("/pattern-intelligence/customer/cust_unknown");
  });

  it("URL-encodes the canonical customer id", async () => {
    pyClientGet.mockResolvedValue({ status: "OK", patterns: [] });
    const app = await makeApp();
    await request(app)
      .get("/api/pattern-intelligence/customer/cust%2Fslash")
      .set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(pyClientGet).toHaveBeenCalledWith("/pattern-intelligence/customer/cust%2Fslash");
  });
});

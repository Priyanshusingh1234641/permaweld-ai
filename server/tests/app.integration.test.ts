import { beforeEach, describe, expect, it, vi } from "vitest";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 14, Part 2 — real Express integration tests against the FULL app
// (imported from src/app.ts, never src/index.ts — index.ts calls
// app.listen() and starts real cron schedulers as a side effect of import,
// confirmed unsafe to import in Phase 13). This exercises the REAL
// middleware stack (helmet, CORS, rate limiters, cookie parsing, error
// handler) together with real routes — a genuine step up from Phase 13's
// per-router mounting, which tested each router in isolation without the
// app's actual middleware chain around it.
//
// pyClient is mocked at the network boundary only — every route's own
// auth/role/validation logic, and the real middleware stack, runs for
// real. No test here sends a real email, writes to Tally, modifies a
// business record, or creates a user.

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: {
    get: pyClientGet,
    post: pyClientPost,
    getBinary: vi.fn(),
    postBinary: vi.fn(),
    delete: vi.fn(),
  },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

beforeEach(() => {
  vi.clearAllMocks();
  pyClientGet.mockResolvedValue({ rows: [] });
  pyClientPost.mockResolvedValue({ status: "ok" });
});

describe("Authentication (full app)", () => {
  it("returns 401 on a protected route with no token", async () => {
    const { default: app } = await import("../src/app");
    const res = await request(app).get("/api/stock/summary");
    expect(res.status).toBe(401);
    expect(res.body).toEqual({ error: "Missing bearer token" });
  });

  it("returns 401 for an invalid token", async () => {
    const { default: app } = await import("../src/app");
    const res = await request(app).get("/api/stock/summary").set("Authorization", "Bearer garbage");
    expect(res.status).toBe(401);
  });

  it("grants access with a valid, real signed token", async () => {
    // RBAC audit fix (2026-11-19, Fix 1) — /api/stock/summary is no
    // longer open to every desk (restricted to md/desk4, see
    // stock.routes.ts), so it no longer fits this test's own intent (any
    // valid, authenticated token should pass requireAuth, independent of
    // per-route authorization). /api/alerts has no role restriction
    // beyond requireAuth for any desk (alerts.routes.ts) and is a purer
    // fit for what this specific test is actually checking.
    const { default: app } = await import("../src/app");
    const res = await request(app).get("/api/alerts").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(200);
  });

  it("/health requires no authentication", async () => {
    const { default: app } = await import("../src/app");
    const res = await request(app).get("/health");
    expect(res.status).toBe(200);
    expect(res.body).toEqual({ status: "ok" });
  });
});

describe("Authorization (full app)", () => {
  it("returns 403 for /api/stock/dispatch-log with an unauthorized role", async () => {
    const { default: app } = await import("../src/app");
    const res = await request(app).get("/api/stock/dispatch-log").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
  });

  it("returns 200 for /api/stock/dispatch-log with an authorized role", async () => {
    const { default: app } = await import("../src/app");
    const res = await request(app).get("/api/stock/dispatch-log").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
  });
});

describe("Legacy /api/alerts (full app)", () => {
  it("returns 200 for any authenticated desk role, forwarding role to FastAPI", async () => {
    const { default: app } = await import("../src/app");
    const res = await request(app).get("/api/alerts").set("Authorization", `Bearer ${tokenFor("desk2")}`);
    expect(res.status).toBe(200);
    expect(pyClientGet).toHaveBeenCalledWith("/alerts", { role: "desk2" });
  });
});

describe("MD Daily Briefing send (full app)", () => {
  it("returns 403 for a non-md role", async () => {
    const { default: app } = await import("../src/app");
    const res = await request(app)
      .post("/api/notifications/send-daily-briefing")
      .set("Authorization", `Bearer ${tokenFor("desk3")}`)
      .send({ to_emails: ["md@example.com"] });
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 400 for an invalid request body", async () => {
    const { default: app } = await import("../src/app");
    const res = await request(app)
      .post("/api/notifications/send-daily-briefing")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ to_emails: "not-an-array" });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("proxies a valid md request through the full middleware stack", async () => {
    pyClientPost.mockResolvedValue({ status: "sent", recipients: ["md@example.com"] });
    const { default: app } = await import("../src/app");
    const res = await request(app)
      .post("/api/notifications/send-daily-briefing")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ to_emails: ["md@example.com"] });
    expect(res.status).toBe(200);
    expect(res.body).toEqual({ status: "sent", recipients: ["md@example.com"] });
  });
});

describe("Smart Feature proxy routes (full app)", () => {
  it("GET /api/stock-intelligence/current — 401/403/200", async () => {
    const { default: app } = await import("../src/app");
    const noAuth = await request(app).get("/api/stock-intelligence/current");
    expect(noAuth.status).toBe(401);

    const wrongRole = await request(app).get("/api/stock-intelligence/current").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(wrongRole.status).toBe(403);

    const rightRole = await request(app).get("/api/stock-intelligence/current").set("Authorization", `Bearer ${tokenFor("desk4")}`);
    expect(rightRole.status).toBe(200);
  });

  it("GET /api/outstanding-intelligence/current — 401/403/200", async () => {
    const { default: app } = await import("../src/app");
    const noAuth = await request(app).get("/api/outstanding-intelligence/current");
    expect(noAuth.status).toBe(401);

    const rightRole = await request(app).get("/api/outstanding-intelligence/current").set("Authorization", `Bearer ${tokenFor("desk3")}`);
    expect(rightRole.status).toBe(200);
  });
});

describe("Error handling (full app)", () => {
  it("returns a safe 500 (not a raw stack trace) when the FastAPI proxy call fails", async () => {
    pyClientGet.mockRejectedValue(new Error("connect ECONNREFUSED 127.0.0.1:8000"));
    const { default: app } = await import("../src/app");
    const res = await request(app).get("/api/alerts").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(500);
    expect(res.body).toHaveProperty("error");
    expect(res.body.error).not.toMatch(/at Object\.<anonymous>/); // never a raw stack trace
  });

  it("returns 400 (not 500) for a request body that fails validation, without ever reaching pyClient", async () => {
    const { default: app } = await import("../src/app");
    const res = await request(app)
      .post("/api/stock/dispatch")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ product_name: "", quantity: "not-a-number" });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 404 for a route that does not exist, not a crash", async () => {
    const { default: app } = await import("../src/app");
    const res = await request(app).get("/api/this-route-does-not-exist");
    expect(res.status).toBe(404);
  });
});

describe("Rate limiting middleware is actually mounted (full app)", () => {
  it("advertises rate-limit headers on an API route", async () => {
    const { default: app } = await import("../src/app");
    const res = await request(app).get("/api/stock/summary").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    // express-rate-limit's legacy headers confirm the global limiter is
    // really mounted in front of /api — not exhausting the real 120/min
    // limit here (too slow, and unnecessary to prove it's wired up).
    expect(res.headers).toHaveProperty("x-ratelimit-limit", "120");
    expect(res.headers).toHaveProperty("x-ratelimit-remaining");
  });
});

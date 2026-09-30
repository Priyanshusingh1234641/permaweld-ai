import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Tally AI Agent — mounts the REAL tallyConnect router with pyClient
// mocked — no real FastAPI call, no real business data touched.

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: pyClientGet, post: pyClientPost },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: tallyConnectRoutes } = await import("../src/routes/tallyConnect.routes");
  const app = express();
  app.use(express.json());
  app.use("/api/tally-connect", tallyConnectRoutes);
  return app;
}

describe("GET /api/tally-connect/data-quality — md-only", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({ categories: {}, counts_by_status: { AVAILABLE: 0, LIMITED: 0, NOT_AVAILABLE: 0 } });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/tally-connect/data-quality");
    expect(res.status).toBe(401);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 403 for a non-md role", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/tally-connect/data-quality").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 200 for md, proxying real data-quality status", async () => {
    pyClientGet.mockResolvedValue({
      categories: { sales: { label: "Sales", status: "LIMITED", real_record_count: 0, reason: "x" } },
      counts_by_status: { AVAILABLE: 0, LIMITED: 1, NOT_AVAILABLE: 0 },
    });
    const app = await makeApp();
    const res = await request(app).get("/api/tally-connect/data-quality").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body.categories.sales.status).toBe("LIMITED");
    expect(pyClientGet).toHaveBeenCalledWith("/tally-connect/data-quality");
  });
});

describe("GET /api/tally-connect/business-summary — md-only", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/tally-connect/business-summary");
    expect(res.status).toBe(401);
  });

  it("returns 200 for md, never fabricating a positive count", async () => {
    pyClientGet.mockResolvedValue({ status: "NOT_AVAILABLE", record_counts: {}, total_records: 0, last_sync_at: null, sync_run_count: 0, observed_canonical_customers: 0 });
    const app = await makeApp();
    const res = await request(app).get("/api/tally-connect/business-summary").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body.status).toBe("NOT_AVAILABLE");
    expect(res.body.total_records).toBe(0);
  });
});

describe("POST /api/tally-connect/query — md-only, grounded AI agent", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientPost.mockResolvedValue({ question: "x", intent: "UNRECOGNIZED", role: "md", canonical_customer_id: null, result: { status: "UNRECOGNIZED" } });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/tally-connect/query").send({ question: "Give me a summary." });
    expect(res.status).toBe(401);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 403 for a non-md role", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tally-connect/query")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ question: "Give me a summary." });
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("rejects a blank question before reaching FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tally-connect/query")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ question: "" });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 200 for md and injects role from the JWT, never trusting a role in the body", async () => {
    pyClientPost.mockResolvedValue({
      question: "Give me a business summary.",
      intent: "BUSINESS_SUMMARY",
      role: "md",
      canonical_customer_id: null,
      result: { status: "NOT_AVAILABLE", total_records: 0 },
    });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tally-connect/query")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ question: "Give me a business summary.", role: "attacker_impersonation" });

    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith(
      "/tally-connect/query",
      expect.objectContaining({ role: "md", question: "Give me a business summary." })
    );
  });

  it("forwards an optional canonical_customer_id for customer-scoped questions", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/tally-connect/query")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ question: "Show me this customer's sales history.", canonical_customer_id: "cust_abc" });

    expect(pyClientPost).toHaveBeenCalledWith(
      "/tally-connect/query",
      expect.objectContaining({ canonical_customer_id: "cust_abc" })
    );
  });

  it("never fabricates an answer for an unrecognized question", async () => {
    pyClientPost.mockResolvedValue({
      question: "What is the weather today?",
      intent: "UNRECOGNIZED",
      role: "md",
      canonical_customer_id: null,
      result: { status: "UNRECOGNIZED", reason: "This question did not match any supported Tally AI Agent intent." },
    });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tally-connect/query")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ question: "What is the weather today?" });

    expect(res.status).toBe(200);
    expect(res.body.result.status).toBe("UNRECOGNIZED");
  });
});

import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 28 — Canonical Customer Identity. Mounts the REAL router with
// pyClient mocked — no real FastAPI call, no real business data touched.

const pyClientGet = vi.fn().mockResolvedValue({ status: "UNMATCHED" });
const pyClientPost = vi.fn().mockResolvedValue({ status: "VERIFIED", canonical_customer_id: "cust_abc" });

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: pyClientGet, post: pyClientPost },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: customerIdentityRoutes } = await import("../src/routes/customerIdentity.routes");
  const app = express();
  app.use(express.json());
  app.use("/api/customer-identity", customerIdentityRoutes);
  return app;
}

describe("Customer Identity routes — md-only", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({ status: "UNMATCHED" });
    pyClientPost.mockResolvedValue({ status: "VERIFIED", canonical_customer_id: "cust_abc" });
  });

  it("GET /:name returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/customer-identity/Acme%20Industries");
    expect(res.status).toBe(401);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("GET /:name returns 403 for desk1", async () => {
    const app = await makeApp();
    const res = await request(app)
      .get("/api/customer-identity/Acme%20Industries")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
  });

  it("GET /:name returns 200 for md, read-only lookup", async () => {
    const app = await makeApp();
    const res = await request(app)
      .get("/api/customer-identity/Acme%20Industries")
      .set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body.status).toBe("UNMATCHED");
    expect(pyClientGet).toHaveBeenCalledWith("/customer-identity/Acme%20Industries");
  });

  it("POST /:name/resolve requires md and forwards source_system", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/customer-identity/Acme%20Industries/resolve")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ source_system: "sales" });
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/customer-identity/Acme%20Industries/resolve", { source_system: "sales" });
  });

  it("GET /reviews/pending returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/customer-identity/reviews/pending");
    expect(res.status).toBe(401);
  });

  it("GET /reviews/pending returns 200 for md", async () => {
    pyClientGet.mockResolvedValue({ reviews: [] });
    const app = await makeApp();
    const res = await request(app)
      .get("/api/customer-identity/reviews/pending")
      .set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body.reviews).toEqual([]);
  });

  it("POST /reviews/:id/resolve injects the real JWT username/role, never trusting the request body", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/customer-identity/reviews/review_123/resolve")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ decision: "VERIFIED", username: "attacker_impersonation", role: "md" });

    expect(pyClientPost).toHaveBeenCalledWith(
      "/customer-identity/reviews/review_123/resolve",
      expect.objectContaining({ decision: "VERIFIED", username: "test_md", role: "md" })
    );
  });

  it("GET /360/:id returns 403 for non-md", async () => {
    const app = await makeApp();
    const res = await request(app)
      .get("/api/customer-identity/360/cust_abc")
      .set("Authorization", `Bearer ${tokenFor("desk3")}`);
    expect(res.status).toBe(403);
  });

  it("GET /360/:id returns 200 for md", async () => {
    pyClientGet.mockResolvedValue({ canonical_customer_id: "cust_abc", identity: {} });
    const app = await makeApp();
    const res = await request(app)
      .get("/api/customer-identity/360/cust_abc")
      .set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body.canonical_customer_id).toBe("cust_abc");
  });
});

// Phase 33 — Real Customer Identity Population.
describe("POST /api/customer-identity/populate/preview — md-only, injects role from JWT", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientPost.mockResolvedValue({ mutates_store: false, combined_counts: {} });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/customer-identity/populate/preview").send({});
    expect(res.status).toBe(401);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 403 for a non-md role", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/customer-identity/populate/preview")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({});
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 200 for md, injects role from the verified JWT — never trusting a role in the body", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/customer-identity/populate/preview")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ role: "attacker_impersonation" });

    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/customer-identity/populate/preview", expect.objectContaining({ role: "md" }));
  });

  it("mutates_store is false — never mutates production identity", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/customer-identity/populate/preview")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({});
    expect(res.body.mutates_store).toBe(false);
  });
});

describe("POST /api/customer-identity/populate — md-only, injects role from JWT", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientPost.mockResolvedValue({ mutates_store: true, combined_counts: {}, newly_created_canonical_customers: 0 });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/customer-identity/populate").send({});
    expect(res.status).toBe(401);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 403 for a non-md role", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/customer-identity/populate")
      .set("Authorization", `Bearer ${tokenFor("desk3")}`)
      .send({});
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 200 for md and forwards optional source_systems", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/customer-identity/populate")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ source_systems: ["sales_data.xlsx"] });

    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/customer-identity/populate", { source_systems: ["sales_data.xlsx"], role: "md" });
  });
});

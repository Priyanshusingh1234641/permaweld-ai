import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 64 — the browser-facing side of per-automation enable/disable.
// Mounts the REAL router with pyClient mocked — no real FastAPI call.
// No dedicated test file existed for agentCoreOperations.routes.ts before
// this phase; scoped here to just the two new routes this phase adds
// (automation-config / automation-config/set), not a retroactive full
// audit of the router's pre-existing routes.

const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: (...args: unknown[]) => pyClientPost(...args) },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/agentCoreOperations.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/agent-core/operations", routes);
  app.use(errorHandler);
  return app;
}

describe("GET /api/agent-core/operations/automation-config", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/agent-core/operations/automation-config");
    expect(res.status).toBe(401);
  });

  it("returns 403 for a non-md role (this whole router is md-only)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/agent-core/operations/automation-config").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("md forwards role from the verified JWT and returns the real job list", async () => {
    pyClientPost.mockResolvedValue({ jobs: { collectionFollowup: { enabled: true } } });
    const app = await makeApp();
    const res = await request(app).get("/api/agent-core/operations/automation-config").set("Authorization", `Bearer ${tokenFor("md")}`);

    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/agent-core/operations/automation-config", { role: "md" });
    expect(res.body).toEqual({ jobs: { collectionFollowup: { enabled: true } } });
  });
});

describe("POST /api/agent-core/operations/automation-config/set", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/agent-core/operations/automation-config/set").send({ job_key: "collectionFollowup", enabled: false });
    expect(res.status).toBe(401);
  });

  it("returns 403 for a non-md role", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/agent-core/operations/automation-config/set")
      .set("Authorization", `Bearer ${tokenFor("desk3")}`)
      .send({ job_key: "collectionFollowup", enabled: false });
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("rejects a malformed body (missing enabled) with a clean 400, never reaching FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/agent-core/operations/automation-config/set")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ job_key: "collectionFollowup" });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("md forwards role/username from the verified JWT, never from the request body — classic impersonation guard", async () => {
    pyClientPost.mockResolvedValue({ enabled: false, updated_at: "2026-10-02T00:00:00Z", updated_by: "priya" });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/agent-core/operations/automation-config/set")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ job_key: "collectionFollowup", enabled: false, role: "attacker-role", username: "attacker" });

    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/agent-core/operations/automation-config/set", {
      job_key: "collectionFollowup",
      enabled: false,
      role: "md",
      username: "test_md",
    });
  });

  it("forwards FastAPI's own error status (e.g. an unknown job key) rather than masking it as a generic 500", async () => {
    const err: any = new Error("Request failed");
    err.response = { status: 400, data: { detail: "'not_a_real_job' is not a known automation job key" } };
    pyClientPost.mockRejectedValue(err);
    const app = await makeApp();

    const res = await request(app)
      .post("/api/agent-core/operations/automation-config/set")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ job_key: "not_a_real_job", enabled: false });

    expect(res.status).toBe(400);
    expect(res.body).toEqual({ detail: "'not_a_real_job' is not a known automation job key" });
  });
});

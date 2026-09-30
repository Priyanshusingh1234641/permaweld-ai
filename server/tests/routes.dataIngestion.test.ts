import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";
import { resetCache } from "../src/services/cache";

// Phase 55 — Continuous Business Data Ingestion & Freshness. Mounts the
// REAL router with pyClient mocked — no real FastAPI call, no real
// business data touched by this test file.

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: (...args: unknown[]) => pyClientGet(...args), post: (...args: unknown[]) => pyClientPost(...args) },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: dataIngestionRoutes } = await import("../src/routes/dataIngestion.routes");
  const app = express();
  app.use(express.json());
  app.use("/api/data-ingestion", dataIngestionRoutes);
  return app;
}

describe("Data Ingestion routes — md-only (Phase 55)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetCache();
    pyClientGet.mockResolvedValue({ sources: [] });
    pyClientPost.mockResolvedValue({ sources: [], changed_count: 0, failed_count: 0, not_available_count: 0 });
  });

  it("returns 401 with no token on GET /status", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/data-ingestion/status");
    expect(res.status).toBe(401);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 403 for a non-md role on GET /status", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/data-ingestion/status").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 403 for a non-md role on POST /refresh — never reaches FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/data-ingestion/refresh").set("Authorization", `Bearer ${tokenFor("desk3")}`);
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("md can fetch status, proxied through FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/data-ingestion/status").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientGet).toHaveBeenCalledWith("/data-ingestion/status");
  });

  it("md can trigger a refresh of a specific source, with role/username from the real JWT — never the body", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/data-ingestion/refresh")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ source_id: "outstanding_data.xlsx", role: "desk1", username: "attacker" });
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/data-ingestion/refresh", {
      role: "md",
      username: "test_md",
      source_id: "outstanding_data.xlsx",
    });
  });

  it("md can trigger a refresh of all sources when source_id is omitted", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/data-ingestion/refresh").set("Authorization", `Bearer ${tokenFor("md")}`).send({});
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/data-ingestion/refresh", { role: "md", username: "test_md", source_id: undefined });
  });

  it("a successful refresh invalidates the status cache so the next GET reflects it", async () => {
    const app = await makeApp();
    await request(app).get("/api/data-ingestion/status").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(pyClientGet).toHaveBeenCalledTimes(1);

    // Second GET within the TTL would normally be a cache hit (no new pyClient call).
    const cachedRes = await request(app).get("/api/data-ingestion/status").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(cachedRes.headers["x-cache"]).toBe("HIT");
    expect(pyClientGet).toHaveBeenCalledTimes(1);

    await request(app).post("/api/data-ingestion/refresh").set("Authorization", `Bearer ${tokenFor("md")}`).send({});

    const afterRefresh = await request(app).get("/api/data-ingestion/status").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(afterRefresh.headers["x-cache"]).toBe("MISS");
    expect(pyClientGet).toHaveBeenCalledTimes(2);
  });
});

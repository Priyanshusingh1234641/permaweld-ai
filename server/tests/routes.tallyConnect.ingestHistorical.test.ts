import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 27 — Automated Append-Only Tally Ingestion. Mounts the REAL
// tallyConnect router with pyClient mocked — no real FastAPI call, no real
// Tally connection, no existing authoritative business file touched.

const pyClientPost = vi.fn().mockResolvedValue({
  status: "OK",
  records_fetched: 0,
  records_added: 0,
  duplicates_skipped: 0,
  errors: [],
});

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: vi.fn() },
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

describe("POST /api/tally-connect/ingest-historical — md-only", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientPost.mockResolvedValue({
      status: "OK",
      records_fetched: 0,
      records_added: 0,
      duplicates_skipped: 0,
      errors: [],
    });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/tally-connect/ingest-historical").send({});
    expect(res.status).toBe(401);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 403 for a non-md role (desk1)", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tally-connect/ingest-historical")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({});
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 200 for md and proxies real statistics from FastAPI", async () => {
    pyClientPost.mockResolvedValue({
      status: "OK",
      records_fetched: 4,
      records_added: 4,
      duplicates_skipped: 0,
      errors: [],
    });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tally-connect/ingest-historical")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({});

    expect(res.status).toBe(200);
    expect(res.body.records_added).toBe(4);
    // MASTER TASK v3, Part 2 — now passes an explicit, longer timeout
    // (see routes/tallyConnect.routes.ts's own INGEST_HISTORICAL_TIMEOUT_MS
    // comment — this endpoint does meaningfully more real work per call now).
    expect(pyClientPost).toHaveBeenCalledWith("/tally-connect/ingest-historical", {}, 180_000);
  });

  it("never exposes raw Tally rows — only the statistics FastAPI itself returns are forwarded", async () => {
    pyClientPost.mockResolvedValue({
      status: "OK",
      records_fetched: 1,
      records_added: 1,
      duplicates_skipped: 0,
      errors: [],
    });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tally-connect/ingest-historical")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({});

    expect(res.body).not.toHaveProperty("rows");
    expect(res.body).not.toHaveProperty("by_entity_raw");
  });
});

describe("GET /api/tally-connect/ingestion-status", () => {
  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/tally-connect/ingestion-status");
    expect(res.status).toBe(401);
  });

  it("returns 200 for md with schedule + status shape", async () => {
    const app = await makeApp();
    const res = await request(app)
      .get("/api/tally-connect/ingestion-status")
      .set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body).toHaveProperty("schedule");
    expect(res.body).toHaveProperty("status");
  });
});

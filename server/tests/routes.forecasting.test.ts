import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// RBAC audit fix (2026-11-19, Fix 5) — /ai-summary is a genuine Claude
// call (~30-35s observed live), now cached server-side (FastAPI, 6h TTL)
// with a `generatedAt` timestamp. This Express route stays a thin
// passthrough — the only thing worth locking in here is that
// `?regenerate=true` actually forwards to FastAPI as a real query
// param, and that a missing/non-"true" value never does.

const pyClientGet = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: (...a: unknown[]) => pyClientGet(...a) },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: forecastingRoutes } = await import("../src/routes/forecasting.routes");
  const app = express();
  app.use(express.json());
  app.use("/api/forecasting", forecastingRoutes);
  return app;
}

describe("GET /api/forecasting/ai-summary", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({ summary: "a real strategic summary", generatedAt: "2026-11-19T00:00:00.000Z" });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/forecasting/ai-summary");
    expect(res.status).toBe(401);
  });

  it("returns 403 for a non-md role", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/forecasting/ai-summary").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("forwards no regenerate param by default — a plain GET", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/forecasting/ai-summary").set("Authorization", `Bearer ${tokenFor("md")}`);

    expect(res.status).toBe(200);
    expect(res.body).toEqual({ summary: "a real strategic summary", generatedAt: "2026-11-19T00:00:00.000Z" });
    expect(pyClientGet).toHaveBeenCalledWith("/forecasting/ai-summary", undefined);
  });

  it("forwards regenerate:true when ?regenerate=true is passed", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/forecasting/ai-summary?regenerate=true").set("Authorization", `Bearer ${tokenFor("md")}`);

    expect(res.status).toBe(200);
    expect(pyClientGet).toHaveBeenCalledWith("/forecasting/ai-summary", { regenerate: true });
  });

  it("any other value for ?regenerate is treated as false, never forwarded", async () => {
    const app = await makeApp();
    await request(app).get("/api/forecasting/ai-summary?regenerate=yes").set("Authorization", `Bearer ${tokenFor("md")}`);

    expect(pyClientGet).toHaveBeenCalledWith("/forecasting/ai-summary", undefined);
  });
});

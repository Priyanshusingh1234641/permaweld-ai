import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// MASTER TASK v4, Phase 7 — audit log viewer routes. Mounts the REAL
// router with pyClient mocked.

const pyClientGet = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: (...args: unknown[]) => pyClientGet(...args) },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/auditLog.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/audit-log", routes);
  app.use(errorHandler);
  return app;
}

describe("Audit log routes (Phase 7) — md-only", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({});
  });

  describe("GET /entries", () => {
    it("returns 401 with no token", async () => {
      const app = await makeApp();
      const res = await request(app).get("/api/audit-log/entries");
      expect(res.status).toBe(401);
    });

    it("returns 403 for a non-md role", async () => {
      const app = await makeApp();
      const res = await request(app).get("/api/audit-log/entries").set("Authorization", `Bearer ${tokenFor("desk1")}`);
      expect(res.status).toBe(403);
    });

    it("md can list entries with pagination forwarded", async () => {
      pyClientGet.mockResolvedValue({ entries: [], total_entries: 0 });
      const app = await makeApp();
      const res = await request(app)
        .get("/api/audit-log/entries?limit=10&offset=5")
        .set("Authorization", `Bearer ${tokenFor("md")}`);
      expect(res.status).toBe(200);
      expect(pyClientGet).toHaveBeenCalledWith("/audit-log/entries", { role: "md", limit: "10", offset: "5" });
    });
  });

  describe("GET /verify", () => {
    it("md can verify the chain", async () => {
      pyClientGet.mockResolvedValue({ valid: true, total_entries: 0 });
      const app = await makeApp();
      const res = await request(app).get("/api/audit-log/verify").set("Authorization", `Bearer ${tokenFor("md")}`);
      expect(res.status).toBe(200);
      expect(pyClientGet).toHaveBeenCalledWith("/audit-log/verify", { role: "md" });
    });

    it("returns 403 for a non-md role", async () => {
      const app = await makeApp();
      const res = await request(app).get("/api/audit-log/verify").set("Authorization", `Bearer ${tokenFor("desk1")}`);
      expect(res.status).toBe(403);
    });
  });
});

import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// MASTER TASK v4, Phase 7 — unified pending-actions list, added to the
// EXISTING agentCoreApprovals.routes.ts. Mounts the REAL router with
// pyClient mocked. Also confirms GET "/unified" is correctly routed
// ahead of GET "/:id" (a real routing-order bug caught while building
// this — "/:id" would otherwise swallow "/unified" as id="unified").

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: (...args: unknown[]) => pyClientGet(...args), post: (...args: unknown[]) => pyClientPost(...args) },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/agentCoreApprovals.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/agent-core/approvals", routes);
  app.use(errorHandler);
  return app;
}

describe("Unified approvals routes (Phase 7)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientPost.mockResolvedValue({ status: "ok" });
  });

  describe("GET /unified", () => {
    it("is routed to the unified list, NOT swallowed by GET /:id", async () => {
      pyClientPost.mockResolvedValue({ pending: [], total_pending: 0 });
      const app = await makeApp();
      const res = await request(app).get("/api/agent-core/approvals/unified").set("Authorization", `Bearer ${tokenFor("md")}`);
      expect(res.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/agent-core/approvals/unified/list", { role: "md" });
      // If routing order were wrong, this would have called .../unified/get instead.
      expect(pyClientPost).not.toHaveBeenCalledWith(expect.stringContaining("/unified/get"), expect.anything());
    });

    it("returns 401 with no token", async () => {
      const app = await makeApp();
      const res = await request(app).get("/api/agent-core/approvals/unified");
      expect(res.status).toBe(401);
    });

    it("returns 403 for a non-md role", async () => {
      const app = await makeApp();
      const res = await request(app).get("/api/agent-core/approvals/unified").set("Authorization", `Bearer ${tokenFor("desk1")}`);
      expect(res.status).toBe(403);
    });
  });

  describe("GET /:id still works for a real id (not shadowed by /unified)", () => {
    it("fetches a real approval by id", async () => {
      pyClientPost.mockResolvedValue({ approval_id: "act_real123" });
      const app = await makeApp();
      const res = await request(app).get("/api/agent-core/approvals/act_real123").set("Authorization", `Bearer ${tokenFor("md")}`);
      expect(res.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/agent-core/approvals/act_real123/get", { role: "md" });
    });
  });

  describe("POST /unified/:sourceType/:itemId/reject", () => {
    it("forwards the reason with role/username from the real JWT", async () => {
      pyClientPost.mockResolvedValue({ status: "rejected" });
      const app = await makeApp();
      const res = await request(app)
        .post("/api/agent-core/approvals/unified/rfq/draft-1/reject")
        .set("Authorization", `Bearer ${tokenFor("md")}`)
        .send({ reason: "wrong pricing", role: "desk1", username: "attacker" });
      expect(res.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/agent-core/approvals/unified/rfq/draft-1/reject", {
        reason: "wrong pricing",
        role: "md",
        username: "test_md",
      });
    });

    it("returns 401 with no token", async () => {
      const app = await makeApp();
      const res = await request(app).post("/api/agent-core/approvals/unified/rfq/draft-1/reject").send({});
      expect(res.status).toBe(401);
    });

    it("returns 403 for a non-md role", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/agent-core/approvals/unified/rfq/draft-1/reject")
        .set("Authorization", `Bearer ${tokenFor("desk1")}`)
        .send({});
      expect(res.status).toBe(403);
    });

    it("forwards a real 404 from FastAPI (unknown item), not a flattened 500", async () => {
      pyClientPost.mockRejectedValue(
        Object.assign(new Error("Request failed with status code 404"), {
          response: { status: 404, data: { detail: "no rfq draft with id 'nonexistent'" } },
        })
      );
      const app = await makeApp();
      const res = await request(app)
        .post("/api/agent-core/approvals/unified/rfq/nonexistent/reject")
        .set("Authorization", `Bearer ${tokenFor("md")}`)
        .send({});
      expect(res.status).toBe(404);
    });
  });
});

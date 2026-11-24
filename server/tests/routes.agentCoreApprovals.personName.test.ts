import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Multi-person accounts — review/approve/reject forward the token's own
// `name` claim as person_name (never a client-supplied value), alongside
// the existing role/username. Mounts the REAL router with pyClient mocked.

const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: vi.fn(), post: (...args: unknown[]) => pyClientPost(...args) },
}));

function tokenFor(username: string, name: string) {
  return signAccessToken({ username, role: "md", name });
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

describe("agentCoreApprovals routes — person_name forwarding", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientPost.mockResolvedValue({ approval_id: "a1", state: "approved" });
  });

  it("POST /:id/review forwards person_name from the verified JWT", async () => {
    const app = await makeApp();
    await request(app).post("/api/agent-core/approvals/a1/review").set("Authorization", `Bearer ${tokenFor("md", "Demo Person 02")}`);

    expect(pyClientPost).toHaveBeenCalledWith(
      "/agent-core/approvals/a1/review",
      expect.objectContaining({ role: "md", username: "md", person_name: "Demo Person 02" })
    );
  });

  it("POST /:id/approve forwards person_name from the verified JWT", async () => {
    const app = await makeApp();
    await request(app).post("/api/agent-core/approvals/a1/approve").set("Authorization", `Bearer ${tokenFor("md", "Priyanshu")}`).send({ note: "looks fine" });

    expect(pyClientPost).toHaveBeenCalledWith(
      "/agent-core/approvals/a1/approve",
      expect.objectContaining({ role: "md", username: "md", person_name: "Priyanshu", note: "looks fine" })
    );
  });

  it("POST /:id/reject forwards person_name from the verified JWT", async () => {
    const app = await makeApp();
    await request(app).post("/api/agent-core/approvals/a1/reject").set("Authorization", `Bearer ${tokenFor("md", "Demo Person 03")}`).send({ note: "not now" });

    expect(pyClientPost).toHaveBeenCalledWith(
      "/agent-core/approvals/a1/reject",
      expect.objectContaining({ role: "md", username: "md", person_name: "Demo Person 03", note: "not now" })
    );
  });

  it("never trusts a client-supplied person_name in the request body", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/agent-core/approvals/a1/approve")
      .set("Authorization", `Bearer ${tokenFor("md", "Demo Person 02")}`)
      .send({ note: "ok", person_name: "attacker-supplied", role: "desk1", username: "attacker" });

    expect(pyClientPost).toHaveBeenCalledWith(
      "/agent-core/approvals/a1/approve",
      expect.objectContaining({ role: "md", username: "md", person_name: "Demo Person 02" })
    );
  });
});

import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 67 — scoped to just the one new route this phase adds
// (GET /api/memory/learning/example-proposals/:proposalId/source), not a
// retroactive full audit of memory.routes.ts's many pre-existing Phase 66
// routes. Mounts the REAL router with pyClient mocked — no real FastAPI
// call. Confirms the same pattern every other route in this file already
// uses: role is forwarded from the verified JWT (never the request body),
// and FastAPI — not Express — is the actual authorization decision point
// (Express has no role check of its own here, by design; see the file's
// own header comment).

const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: (...args: unknown[]) => pyClientPost(...args) },
}));

function tokenFor(role: string, username = `test_${role}`) {
  return signAccessToken({ username, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/memory.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/memory", routes);
  app.use(errorHandler);
  return app;
}

describe("GET /api/memory/learning/example-proposals/:proposalId/source", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/memory/learning/example-proposals/prop_1/source");
    expect(res.status).toBe(401);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("forwards role from the verified JWT, never a client-supplied value", async () => {
    pyClientPost.mockResolvedValue({ available: true, source: "conversation_memory", content: "hello" });
    const app = await makeApp();
    const res = await request(app)
      .get("/api/memory/learning/example-proposals/prop_1/source")
      .set("Authorization", `Bearer ${tokenFor("md")}`);

    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/memory/learning/example-proposals/prop_1/source", { role: "md" });
    expect(res.body).toEqual({ available: true, source: "conversation_memory", content: "hello" });
  });

  it("a non-md caller's role is still forwarded honestly (FastAPI, not Express, rejects it)", async () => {
    pyClientPost.mockRejectedValue({ response: { status: 403, data: { detail: "role 'desk1' is not authorized to view a learning example proposal's source (md only)" } } });
    const app = await makeApp();
    const res = await request(app)
      .get("/api/memory/learning/example-proposals/prop_1/source")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`);

    expect(pyClientPost).toHaveBeenCalledWith("/memory/learning/example-proposals/prop_1/source", { role: "desk1" });
    expect(res.status).toBe(403);
  });

  it("URL-encodes the proposal id before forwarding to FastAPI", async () => {
    pyClientPost.mockResolvedValue({ available: false, source: "conversation_memory" });
    const app = await makeApp();
    await request(app)
      .get("/api/memory/learning/example-proposals/prop%2Fweird/source")
      .set("Authorization", `Bearer ${tokenFor("md")}`);

    expect(pyClientPost).toHaveBeenCalledWith("/memory/learning/example-proposals/prop%2Fweird/source", { role: "md" });
  });
});

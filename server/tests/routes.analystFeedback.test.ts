import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// MASTER TASK v3, Part 3 — Data Analyst AI 👍/👎 feedback.
// Mounts the REAL router with pyClient mocked — no real FastAPI call.

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: (...args: unknown[]) => pyClientGet(...args), post: (...args: unknown[]) => pyClientPost(...args) },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/analystFeedback.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/analyst-feedback", routes);
  app.use(errorHandler);
  return app;
}

describe("Analyst feedback routes — md only (MASTER TASK v3, Part 3)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({ feedback: [] });
    pyClientPost.mockResolvedValue({ status: "ok" });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/analyst-feedback");
    expect(res.status).toBe(401);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 403 for a non-md role (e.g. desk1)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/analyst-feedback").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("md can list feedback", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/analyst-feedback").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientGet).toHaveBeenCalledWith("/analyst-feedback", { role: "md" });
  });

  it("md can pass a limit query param through", async () => {
    const app = await makeApp();
    await request(app).get("/api/analyst-feedback?limit=5").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(pyClientGet).toHaveBeenCalledWith("/analyst-feedback", { role: "md", limit: 5 });
  });

  it("md can submit feedback, with role/username from the real JWT never the body", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/analyst-feedback")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ question: "Omega Magna sales year-wise", rating: "up", tool_name: "query_metric", role: "desk1", username: "attacker" });

    expect(pyClientPost).toHaveBeenCalledWith("/analyst-feedback", {
      role: "md",
      username: "test_md",
      // Multi-person accounts — the token's own `name` claim, never a
      // client-supplied value.
      person_name: "Test md",
      question: "Omega Magna sales year-wise",
      rating: "up",
      tool_name: "query_metric",
      tool_args: undefined,
      comment: undefined,
    });
  });

  it("desk1 is rejected from submitting feedback", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/analyst-feedback")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ question: "q", rating: "down" });
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("a real 400 (invalid rating) from FastAPI is forwarded, not flattened to 500", async () => {
    pyClientPost.mockRejectedValue(
      Object.assign(new Error("Request failed with status code 400"), {
        response: { status: 400, data: { detail: "rating must be 'up' or 'down'" } },
      })
    );
    const app = await makeApp();
    const res = await request(app)
      .post("/api/analyst-feedback")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ question: "q", rating: "sideways" });
    expect(res.status).toBe(400);
    expect(res.body.detail).toBe("rating must be 'up' or 'down'");
  });
});

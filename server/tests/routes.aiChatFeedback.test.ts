import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// MASTER TASK v3, Item 9 (2026-11-10) — 👍/👎 feedback on JARVIS answers.
// Mounts the REAL router with pyClient mocked — no real FastAPI call.

const pyClientPost = vi.fn().mockResolvedValue({ status: "recorded", feedback_id: "fb_test" });
const pyClientGet = vi.fn().mockResolvedValue({ feedback: [] });

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: pyClientGet },
}));

function tokenFor(role: string, username = `test_${role}`) {
  return signAccessToken({ username, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: aiChatRoutes } = await import("../src/routes/aiChat.routes");
  const app = express();
  app.use(express.json());
  app.use("/api/ai", aiChatRoutes);
  return app;
}

beforeEach(() => {
  vi.clearAllMocks();
  pyClientPost.mockResolvedValue({ status: "recorded", feedback_id: "fb_test" });
  pyClientGet.mockResolvedValue({ feedback: [] });
});

describe("POST /api/ai/feedback — answer/data_as_of fields", () => {
  it("forwards answer and data_as_of through to FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/ai/feedback")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({
        question: "What is OMEGA sales this year?",
        tools_used: ["query_metric"],
        grounded_answer_status: "ok",
        accepted: true,
        answer: "OMEGA sales this year are Rs 4.6 crore.",
        data_as_of: "2026-10-05",
      });
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith(
      "/ai/chat/feedback",
      expect.objectContaining({
        answer: "OMEGA sales this year are Rs 4.6 crore.",
        data_as_of: "2026-10-05",
        role: "desk1",
        username: "test_desk1",
      })
    );
  });

  it("accepts a thumbs-down with an optional comment (explanation) and no data_as_of", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/ai/feedback")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({
        question: "Who are our top customers?",
        tools_used: ["query_metric", "get_customer_360"],
        grounded_answer_status: "ok",
        accepted: false,
        explanation: "Named the wrong customer.",
        answer: "Top customer is Acme Ltd.",
        data_as_of: null,
      });
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith(
      "/ai/chat/feedback",
      expect.objectContaining({ accepted: false, explanation: "Named the wrong customer.", data_as_of: null })
    );
  });

  it("never requires answer/data_as_of — both are optional", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/ai/feedback")
      .set("Authorization", `Bearer ${tokenFor("desk3")}`)
      .send({ question: "q", tools_used: [], grounded_answer_status: "ok", accepted: true });
    expect(res.status).toBe(200);
  });
});

describe("GET /api/ai/feedback/list — md-only review list", () => {
  it("returns 403 for a non-md role, never reaching FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/ai/feedback/list").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/ai/feedback/list");
    expect(res.status).toBe(401);
  });

  it("forwards role=md and the real list to an md caller", async () => {
    pyClientGet.mockResolvedValue({
      feedback: [
        { feedback_id: "fb_1", question: "q1", answer: "a1", accepted: true, tools_used: [], created_at: "t1" },
      ],
    });
    const app = await makeApp();
    const res = await request(app).get("/api/ai/feedback/list").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body.feedback).toHaveLength(1);
    expect(pyClientGet).toHaveBeenCalledWith("/ai/chat/feedback/list", { role: "md", limit: undefined });
  });

  it("forwards an explicit ?limit= query param as a number", async () => {
    const app = await makeApp();
    await request(app).get("/api/ai/feedback/list?limit=10").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(pyClientGet).toHaveBeenCalledWith("/ai/chat/feedback/list", { role: "md", limit: 10 });
  });
});

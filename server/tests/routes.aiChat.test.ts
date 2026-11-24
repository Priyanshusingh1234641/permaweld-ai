import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 43 — /api/ai/chat RBAC/auth boundary. Mounts the REAL router with
// pyClient mocked — no real FastAPI call, no real Claude call, no real
// business data touched.

const pyClientPost = vi.fn().mockResolvedValue({ answer: "ok", status: "ok", tool_calls: [] });

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost },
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

describe("POST /api/ai/chat", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientPost.mockResolvedValue({ answer: "ok", status: "ok", tool_calls: [] });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/ai/chat").send({ message: "hi" });
    expect(res.status).toBe(401);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("rejects an empty message with a validation error, never reaching FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/ai/chat")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ message: "" });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("any authenticated role reaches the endpoint (per-tool authorization happens server-side)", async () => {
    const app = await makeApp();
    for (const role of ["md", "desk1", "desk2", "desk3", "desk4"]) {
      const res = await request(app)
        .post("/api/ai/chat")
        .set("Authorization", `Bearer ${tokenFor(role)}`)
        .send({ message: "How is business doing?" });
      expect(res.status).toBe(200);
    }
  });

  it("forwards role/username from the verified JWT — never from the request body", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/ai/chat")
      .set("Authorization", `Bearer ${tokenFor("desk3", "priya")}`)
      .send({ message: "hi", role: "md", username: "attacker_impersonation" });

    // Phase 52 — chatSchema now defaults `channel` to "text" (see
    // aiChat.routes.ts). Phase 63 — chatSchema now also defaults `history`
    // to [] (conversational context — see that file's own comment). Both
    // assertions are updated to this new, intentional shape, not
    // weakened — role/username still must come only from the verified
    // JWT, never the request body.
    expect(pyClientPost).toHaveBeenCalledWith("/ai/chat", { message: "hi", channel: "text", history: [], role: "desk3", username: "priya" });
  });

  it("returns the real backend result body unchanged", async () => {
    pyClientPost.mockResolvedValue({ answer: "Outstanding for Acme Ltd is Rs 5,00,000.", status: "ok", tool_calls: [{ tool_name: "get_outstanding_intelligence", status: "executed", duration_ms: 42 }] });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/ai/chat")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ message: "Acme Ltd outstanding?" });

    expect(res.status).toBe(200);
    expect(res.body.answer).toBe("Outstanding for Acme Ltd is Rs 5,00,000.");
    expect(res.body.tool_calls[0].tool_name).toBe("get_outstanding_intelligence");
  });

  // Phase 90 — Screen-Aware JARVIS. `current_screen` is optional and
  // forwarded through unchanged, same pattern as conversation_id above.
  it("forwards current_screen through to FastAPI when the frontend sends one", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/ai/chat")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ message: "What is this page?", current_screen: "/outstanding" });

    expect(pyClientPost).toHaveBeenCalledWith("/ai/chat", {
      message: "What is this page?",
      channel: "text",
      history: [],
      conversation_id: undefined,
      current_screen: "/outstanding",
      role: "md",
      username: expect.any(String),
    });
  });

  it("omits current_screen (byte-identical to every pre-Phase-90 request) when the frontend sends none", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/ai/chat")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ message: "hi" });

    expect(pyClientPost).toHaveBeenCalledWith("/ai/chat", { message: "hi", channel: "text", history: [], role: "md", username: expect.any(String) });
  });

  it("rejects an oversized current_screen with a validation error, never reaching FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/ai/chat")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ message: "hi", current_screen: "/" + "a".repeat(300) });

    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("does not leak the Authorization header value into the FastAPI call body", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/ai/chat")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ message: "hi" });

    const forwardedBody = pyClientPost.mock.calls[0][1];
    expect(JSON.stringify(forwardedBody)).not.toContain("Bearer");
  });
});

// Multi-person accounts — /feedback forwards the token's own `name`
// claim as person_name (never a client-supplied value), alongside the
// existing role/username.
describe("POST /api/ai/feedback", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientPost.mockResolvedValue({ status: "recorded", feedback_id: "fb_1" });
  });

  it("forwards person_name from the verified JWT's own name claim", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/ai/feedback")
      .set("Authorization", `Bearer ${tokenFor("md", "md")}`)
      .send({ question: "q", tools_used: [], grounded_answer_status: "ok", accepted: true });

    expect(pyClientPost).toHaveBeenCalledWith(
      "/ai/chat/feedback",
      expect.objectContaining({ role: "md", username: "md", person_name: "Test md" })
    );
  });
});

import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 63 — end-to-end coverage for the real security fix: previously
// any authenticated md/desk1/desk2/desk3 user could read/draft-reply/send
// as ANY other role's connected Gmail account just by changing the :role
// path param (requireRole alone only confirms the caller has SOME valid
// desk role, never that :role belongs to them). Mounts the REAL router
// with pyClient mocked — no real Gmail/FastAPI call. requireOwnRoleOrMd's
// own unit coverage lives in middleware.auth.test.ts; this file confirms
// it is actually wired into every gmail.routes.ts route, not just that
// the function itself works in isolation.

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: (...args: unknown[]) => pyClientGet(...args), post: (...args: unknown[]) => pyClientPost(...args) },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/gmail.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/gmail", routes);
  app.use(errorHandler);
  return app;
}

describe("Gmail routes — cross-account access control (Phase 63 security fix)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({ connected: false, web_oauth_configured: true });
    pyClientPost.mockResolvedValue({ status: "ok" });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/gmail/status/desk1");
    expect(res.status).toBe(401);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 403 for a role entirely outside md/desk1/desk2/desk3", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/gmail/status/desk1").set("Authorization", `Bearer ${tokenFor("desk4")}`);
    expect(res.status).toBe(403);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("a valid desk role CANNOT read another desk's own inbox — the real bug this phase fixes", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/gmail/status/desk2").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(res.body).toEqual({ error: "You can only access your own account" });
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("a valid desk role CAN read its own inbox", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/gmail/status/desk1").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(200);
    expect(pyClientGet).toHaveBeenCalledWith("/gmail/status/desk1");
  });

  it("md CAN read any desk's inbox by design", async () => {
    const app = await makeApp();
    for (const target of ["md", "desk1", "desk2", "desk3"]) {
      pyClientGet.mockClear();
      const res = await request(app).get(`/api/gmail/status/${target}`).set("Authorization", `Bearer ${tokenFor("md")}`);
      expect(res.status).toBe(200);
      expect(pyClientGet).toHaveBeenCalledWith(`/gmail/status/${target}`);
    }
  });

  it("the cross-account block applies to every route, not just status — emails/categorize/generate-reply/send", async () => {
    const app = await makeApp();
    const token = tokenFor("desk1");

    const getRes = await request(app).get("/api/gmail/emails/desk2").set("Authorization", `Bearer ${token}`);
    expect(getRes.status).toBe(403);

    const categorizeRes = await request(app)
      .post("/api/gmail/categorize/desk2")
      .set("Authorization", `Bearer ${token}`)
      .send({ subject: "s", body: "b" });
    expect(categorizeRes.status).toBe(403);

    const replyRes = await request(app)
      .post("/api/gmail/generate-reply/desk2")
      .set("Authorization", `Bearer ${token}`)
      .send({ email: {} });
    expect(replyRes.status).toBe(403);

    const sendRes = await request(app)
      .post("/api/gmail/send/desk2")
      .set("Authorization", `Bearer ${token}`)
      .send({ to_email: "x@y.com", subject: "s", body: "b", send_token: "t" });
    expect(sendRes.status).toBe(403);

    expect(pyClientGet).not.toHaveBeenCalled();
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("prepare-send forwards to the new FastAPI confirm-before-send endpoint for the caller's own role", async () => {
    pyClientPost.mockResolvedValue({ send_token: "tok-123", expires_in_seconds: 600 });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/gmail/prepare-send/desk1")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ to_email: "x@y.com", subject: "Hi", body: "Hello" });
    expect(res.status).toBe(200);
    expect(res.body).toEqual({ send_token: "tok-123", expires_in_seconds: 600 });
    expect(pyClientPost).toHaveBeenCalledWith("/gmail/prepare-send/desk1", { to_email: "x@y.com", subject: "Hi", body: "Hello" });
  });

  it("send-reply/send require a send_token in the request body (schema-level, before the role check even matters)", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/gmail/send-reply/desk1")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ email_id: "e1", thread_id: "t1", to_email: "x@y.com", subject: "Hi", body: "Hello" }); // no send_token
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });
});

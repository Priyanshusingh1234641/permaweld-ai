import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 13, Track C — Priority A test #8. Mounts the REAL notifications
// router with pyClient mocked — no real email is ever sent by this test
// file. The Kill-Switch check itself lives in FastAPI (already covered
// live in Phase 12's own verification and by test_phase12_daily_briefing_send.py
// on the Python side); this test covers only the Express-layer auth,
// role, and validation gates plus the proxy call shape.

const pyClientPost = vi.fn().mockResolvedValue({ status: "sent", recipients: ["md@example.com"] });

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: pyClientPost, get: vi.fn() },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: notificationsRoutes } = await import("../src/routes/notifications.routes");
  const app = express();
  app.use(express.json());
  app.use("/api/notifications", notificationsRoutes);
  return app;
}

describe("POST /api/notifications/send-daily-briefing", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/notifications/send-daily-briefing").send({ to_emails: ["md@example.com"] });
    expect(res.status).toBe(401);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 403 for desk1 (md-only)", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/notifications/send-daily-briefing")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ to_emails: ["md@example.com"] });
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 400 for a malformed email address, never reaching pyClient", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/notifications/send-daily-briefing")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ to_emails: ["not-an-email"] });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 400 for an empty recipient list", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/notifications/send-daily-briefing")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ to_emails: [] });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("proxies a valid md request to FastAPI with exactly the given recipients (never a default list)", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/notifications/send-daily-briefing")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ to_emails: ["md@example.com"] });
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/notifications/send-daily-briefing", { to_emails: ["md@example.com"] });
    expect(res.body).toEqual({ status: "sent", recipients: ["md@example.com"] });
  });
});

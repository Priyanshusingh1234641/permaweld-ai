import crypto from "crypto";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// MASTER TASK v4, Phase 6 — WhatsApp Cloud API. Mounts the REAL router
// with pyClient mocked — no real FastAPI call, no real network call to
// Meta. The webhook routes have no requireAuth; signature verification
// is the real security boundary, exercised here with a genuine HMAC
// computed the same way Meta would.

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: (...args: unknown[]) => pyClientGet(...args), post: (...args: unknown[]) => pyClientPost(...args) },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

function signBody(body: Buffer, secret: string): string {
  return "sha256=" + crypto.createHmac("sha256", secret).update(body).digest("hex");
}

const ORIGINAL_ENV = { ...process.env };

async function makeApp() {
  const { default: routes } = await import("../src/routes/whatsappCloud.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  // Mirrors app.ts's own real skip — the webhook route's own
  // express.raw() middleware needs the untouched byte stream; the
  // global json() parser must never run on this exact path first.
  app.use((req, res, next) => {
    if (req.path === "/api/whatsapp-cloud/webhook" && req.method === "POST") return next();
    express.json()(req, res, next);
  });
  app.use("/api/whatsapp-cloud", routes);
  app.use(errorHandler);
  return app;
}

describe("WhatsApp Cloud API routes (Phase 6)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({});
    pyClientPost.mockResolvedValue({ status: "ok" });
    process.env = { ...ORIGINAL_ENV, WHATSAPP_APP_SECRET: "test-app-secret" };
  });

  afterEach(() => {
    process.env = { ...ORIGINAL_ENV };
  });

  describe("GET /webhook (Meta subscription handshake)", () => {
    it("forwards hub.* query params and returns the challenge", async () => {
      pyClientGet.mockResolvedValue("real-challenge-value");
      const app = await makeApp();
      const res = await request(app)
        .get("/api/whatsapp-cloud/webhook")
        .query({ "hub.mode": "subscribe", "hub.verify_token": "my-token", "hub.challenge": "real-challenge-value" });
      expect(res.status).toBe(200);
      expect(res.text).toBe("real-challenge-value");
      expect(pyClientGet).toHaveBeenCalledWith("/whatsapp-cloud/webhook/verify", {
        mode: "subscribe",
        token: "my-token",
        challenge: "real-challenge-value",
      });
    });
  });

  describe("POST /webhook (real delivery)", () => {
    it("a correctly signed body is forwarded to FastAPI", async () => {
      const app = await makeApp();
      const bodyObj = { entry: [] };
      const rawBody = Buffer.from(JSON.stringify(bodyObj));
      const signature = signBody(rawBody, "test-app-secret");

      // supertest/superagent would otherwise JSON-re-wrap a Buffer
      // passed to .send() (as {"type":"Buffer","data":[...]}) instead
      // of transmitting it verbatim — sending the equivalent string
      // avoids that, so the server receives the EXACT bytes the
      // signature above was computed over, matching a real Meta
      // delivery's raw body.
      const res = await request(app)
        .post("/api/whatsapp-cloud/webhook")
        .set("Content-Type", "application/json")
        .set("x-hub-signature-256", signature)
        .send(rawBody.toString("utf-8"));

      expect(res.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/whatsapp-cloud/webhook", bodyObj);
    });

    it("a tampered/wrong signature is rejected with 403, never forwarded", async () => {
      const app = await makeApp();
      const rawBody = Buffer.from(JSON.stringify({ entry: [] }));

      const res = await request(app)
        .post("/api/whatsapp-cloud/webhook")
        .set("Content-Type", "application/json")
        .set("x-hub-signature-256", "sha256=0000000000000000000000000000000000000000000000000000000000000000")
        .send(rawBody.toString("utf-8"));

      expect(res.status).toBe(403);
      expect(pyClientPost).not.toHaveBeenCalled();
    });

    it("a missing signature header is rejected", async () => {
      const app = await makeApp();
      const res = await request(app).post("/api/whatsapp-cloud/webhook").set("Content-Type", "application/json").send("{}");
      expect(res.status).toBe(403);
      expect(pyClientPost).not.toHaveBeenCalled();
    });

    it("when WHATSAPP_APP_SECRET is unset, every delivery is rejected (safe default)", async () => {
      process.env = { ...ORIGINAL_ENV };
      delete process.env.WHATSAPP_APP_SECRET;
      const app = await makeApp();
      const rawBody = Buffer.from(JSON.stringify({ entry: [] }));
      const signature = signBody(rawBody, "test-app-secret");

      const res = await request(app)
        .post("/api/whatsapp-cloud/webhook")
        .set("Content-Type", "application/json")
        .set("x-hub-signature-256", signature)
        .send(rawBody.toString("utf-8"));

      expect(res.status).toBe(403);
      expect(pyClientPost).not.toHaveBeenCalled();
    });
  });

  describe("authenticated routes (md-only)", () => {
    it("GET /status returns 401 with no token", async () => {
      const app = await makeApp();
      const res = await request(app).get("/api/whatsapp-cloud/status");
      expect(res.status).toBe(401);
    });

    it("GET /status rejects a non-md role", async () => {
      const app = await makeApp();
      const res = await request(app).get("/api/whatsapp-cloud/status").set("Authorization", `Bearer ${tokenFor("desk1")}`);
      expect(res.status).toBe(403);
    });

    it("md can view status", async () => {
      pyClientGet.mockResolvedValue({ whatsapp_enabled: false });
      const app = await makeApp();
      const res = await request(app).get("/api/whatsapp-cloud/status").set("Authorization", `Bearer ${tokenFor("md")}`);
      expect(res.status).toBe(200);
      expect(pyClientGet).toHaveBeenCalledWith("/whatsapp-cloud/status", { role: "md" });
    });

    it("md can queue an outbound draft, with role/username from the real JWT", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/whatsapp-cloud/outbound/queue")
        .set("Authorization", `Bearer ${tokenFor("md")}`)
        .send({ template_name: "rfq_acknowledgement", to_number: "919999999999", role: "desk1", username: "attacker" });
      expect(res.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/whatsapp-cloud/outbound/queue", {
        role: "md",
        username: "test_md",
        template_name: "rfq_acknowledgement",
        to_number: "919999999999",
        params: {},
      });
    });

    it("rejects a blank template_name at the schema level", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/whatsapp-cloud/outbound/queue")
        .set("Authorization", `Bearer ${tokenFor("md")}`)
        .send({ template_name: "", to_number: "919999999999" });
      expect(res.status).toBe(400);
      expect(pyClientPost).not.toHaveBeenCalled();
    });

    it("md can approve and reject an outbound draft", async () => {
      const app = await makeApp();
      const approveRes = await request(app)
        .post("/api/whatsapp-cloud/outbound/drafts/d1/approve")
        .set("Authorization", `Bearer ${tokenFor("md")}`);
      expect(approveRes.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/whatsapp-cloud/outbound/drafts/d1/approve", { role: "md", username: "test_md" });

      const rejectRes = await request(app)
        .post("/api/whatsapp-cloud/outbound/drafts/d1/reject")
        .set("Authorization", `Bearer ${tokenFor("md")}`);
      expect(rejectRes.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/whatsapp-cloud/outbound/drafts/d1/reject", { role: "md", username: "test_md" });
    });
  });
});

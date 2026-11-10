import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 59 — Payment Collection Intelligence & Cash Flow Monitoring.
// Mounts the REAL router with pyClient mocked — no real FastAPI call, no
// real business data touched, no real customer message sent.

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: (...args: unknown[]) => pyClientGet(...args), post: (...args: unknown[]) => pyClientPost(...args) },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/collectionIntelligence.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/collection-intelligence", routes);
  app.use(errorHandler);
  return app;
}

describe("Collection Intelligence routes — md/desk3 (Phase 59)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({});
    pyClientPost.mockResolvedValue({ status: "ok" });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/collection-intelligence/dashboard");
    expect(res.status).toBe(401);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 403 for a role outside md/desk3 (e.g. desk1)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/collection-intelligence/dashboard").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("desk3 can view the dashboard, with role forwarded from the real JWT", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/collection-intelligence/dashboard").set("Authorization", `Bearer ${tokenFor("desk3")}`);
    expect(res.status).toBe(200);
    expect(pyClientGet).toHaveBeenCalledWith("/collection-intelligence/dashboard", { role: "desk3" });
  });

  it("desk3 can view recorded receipts for a customer", async () => {
    const app = await makeApp();
    const res = await request(app)
      .get("/api/collection-intelligence/receipts/Acme%20Ltd")
      .set("Authorization", `Bearer ${tokenFor("desk3")}`);
    expect(res.status).toBe(200);
    expect(pyClientGet).toHaveBeenCalledWith("/collection-intelligence/receipts/Acme%20Ltd", { role: "desk3" });
  });

  it("only md can trigger a manual sweep — desk3 is rejected even though desk3 can view the dashboard", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/collection-intelligence/sweep").set("Authorization", `Bearer ${tokenFor("desk3")}`);
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("md can trigger a manual sweep", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/collection-intelligence/sweep").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/collection-intelligence/sweep", { role: "md", username: "test_md", triggered_by: "manual" });
  });

  it("only md can update collection configuration — desk3 is rejected", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/collection-intelligence/config")
      .set("Authorization", `Bearer ${tokenFor("desk3")}`)
      .send({ auto_task_creation_enabled: true });
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("md can update collection configuration, with role/username from the real JWT never the body", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/collection-intelligence/config")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ auto_task_creation_enabled: true, role: "desk3", username: "attacker" });
    expect(pyClientPost).toHaveBeenCalledWith(
      "/collection-intelligence/config",
      expect.objectContaining({ role: "md", username: "test_md", auto_task_creation_enabled: true })
    );
  });

  it("creating a task sends role/username from the real JWT, never the request body", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/collection-intelligence/tasks")
      .set("Authorization", `Bearer ${tokenFor("desk3")}`)
      .send({ customer_name: "Acme Ltd", assigned_to: "desk3_user", due_date: "2026-10-05", role: "md", username: "attacker" });

    expect(pyClientPost).toHaveBeenCalledWith(
      "/collection-intelligence/tasks",
      expect.objectContaining({ role: "desk3", username: "test_desk3", customer_name: "Acme Ltd" })
    );
  });

  it("rejects task creation with a blank customer_name at the schema level", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/collection-intelligence/tasks")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ customer_name: "", assigned_to: "desk3", due_date: "2026-10-05" });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("rejects an invalid priority at the schema level", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/collection-intelligence/tasks")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ customer_name: "Acme", assigned_to: "desk3", due_date: "2026-10-05", priority: "URGENT" });
    expect(res.status).toBe(400);
  });

  it("rejects an invalid task status at the schema level", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/collection-intelligence/tasks/task_abc")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ status: "IN_PROGRESS" }); // not a real status
    expect(res.status).toBe(400);
  });

  it("a real 404 (task not found / wrong domain) is forwarded correctly, not flattened to 500", async () => {
    pyClientPost.mockRejectedValue(
      Object.assign(new Error("Request failed with status code 404"), {
        response: { status: 404, data: { detail: "Unknown collection task: task_x" } },
      })
    );
    const app = await makeApp();
    const res = await request(app)
      .post("/api/collection-intelligence/tasks/task_x")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ status: "COMPLETED" });
    expect(res.status).toBe(404);
    expect(res.body.error).toBe("Unknown collection task: task_x");
  });

  it("fetching receipts URL-encodes a client name containing special characters", async () => {
    const app = await makeApp();
    await request(app)
      .get("/api/collection-intelligence/receipts/" + encodeURIComponent("A & B Traders"))
      .set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(pyClientGet).toHaveBeenCalledWith(`/collection-intelligence/receipts/${encodeURIComponent("A & B Traders")}`, { role: "md" });
  });

  // MASTER TASK v3, Part 8 — Collections Agent, draft mode only.
  describe("draft-followups / queue-followup-drafts", () => {
    it("desk3 can preview drafts (read-only)", async () => {
      pyClientGet.mockResolvedValue({ status: "OK", drafts: [{ client_name: "Acme Co", subject: "s", body: "b" }] });
      const app = await makeApp();
      const res = await request(app).get("/api/collection-intelligence/draft-followups").set("Authorization", `Bearer ${tokenFor("desk3")}`);
      expect(res.status).toBe(200);
      expect(res.body.drafts[0].client_name).toBe("Acme Co");
      expect(pyClientGet).toHaveBeenCalledWith("/collection-intelligence/draft-followups", { role: "desk3" });
    });

    it("md can queue the drafts to the TEST MODE outbox", async () => {
      pyClientPost.mockResolvedValue({ status: "OK", queued: [{ client_name: "Acme Co", outbox_id: "abc" }] });
      const app = await makeApp();
      const res = await request(app).post("/api/collection-intelligence/queue-followup-drafts").set("Authorization", `Bearer ${tokenFor("md")}`);
      expect(res.status).toBe(200);
      expect(res.body.queued[0].outbox_id).toBe("abc");
      expect(pyClientPost).toHaveBeenCalledWith("/collection-intelligence/queue-followup-drafts?role=md", {});
    });

    it("an unauthorized role is rejected before the route handler ever runs", async () => {
      const app = await makeApp();
      const res = await request(app).get("/api/collection-intelligence/draft-followups").set("Authorization", `Bearer ${tokenFor("desk1")}`);
      expect(res.status).toBe(403);
      expect(pyClientGet).not.toHaveBeenCalled();
    });
  });

  // MASTER TASK v4, Phase 2 — Payment Chaser. Generate/list stay at
  // md/desk3; approve/reject and dispute-flag changes are md-only.
  describe("payment-chaser", () => {
    it("desk3 can generate drafts, with role/username from the real JWT", async () => {
      pyClientPost.mockResolvedValue({ status: "OK", created: [], skipped: [] });
      const app = await makeApp();
      const res = await request(app)
        .post("/api/collection-intelligence/payment-chaser/generate")
        .set("Authorization", `Bearer ${tokenFor("desk3")}`)
        .send({ role: "md", username: "attacker" });
      expect(res.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/collection-intelligence/payment-chaser/generate", {
        role: "desk3",
        username: "test_desk3",
      });
    });

    it("desk3 can list drafts with an optional status filter", async () => {
      pyClientGet.mockResolvedValue({ drafts: [] });
      const app = await makeApp();
      const res = await request(app)
        .get("/api/collection-intelligence/payment-chaser/drafts?status=draft")
        .set("Authorization", `Bearer ${tokenFor("desk3")}`);
      expect(res.status).toBe(200);
      expect(pyClientGet).toHaveBeenCalledWith("/collection-intelligence/payment-chaser/drafts", { role: "desk3", status: "draft" });
    });

    it("md can get a single draft", async () => {
      pyClientGet.mockResolvedValue({ draft_id: "d1" });
      const app = await makeApp();
      const res = await request(app)
        .get("/api/collection-intelligence/payment-chaser/drafts/d1")
        .set("Authorization", `Bearer ${tokenFor("md")}`);
      expect(res.status).toBe(200);
      expect(pyClientGet).toHaveBeenCalledWith("/collection-intelligence/payment-chaser/drafts/d1", { role: "md" });
    });

    it("desk3 cannot approve a draft — md only", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/collection-intelligence/payment-chaser/drafts/d1/approve")
        .set("Authorization", `Bearer ${tokenFor("desk3")}`)
        .send({ channel: "email", language: "en" });
      expect(res.status).toBe(403);
      expect(pyClientPost).not.toHaveBeenCalled();
    });

    it("md approving forwards channel/language with role/username from the real JWT, never the body", async () => {
      pyClientPost.mockResolvedValue({ status: "approved" });
      const app = await makeApp();
      const res = await request(app)
        .post("/api/collection-intelligence/payment-chaser/drafts/d1/approve")
        .set("Authorization", `Bearer ${tokenFor("md")}`)
        .send({ channel: "whatsapp", language: "hi", role: "desk3", username: "attacker" });
      expect(res.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/collection-intelligence/payment-chaser/drafts/d1/approve", {
        role: "md",
        username: "test_md",
        channel: "whatsapp",
        language: "hi",
      });
    });

    it("rejects an invalid channel at the schema level", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/collection-intelligence/payment-chaser/drafts/d1/approve")
        .set("Authorization", `Bearer ${tokenFor("md")}`)
        .send({ channel: "sms", language: "en" });
      expect(res.status).toBe(400);
      expect(pyClientPost).not.toHaveBeenCalled();
    });

    it("md can reject a draft", async () => {
      pyClientPost.mockResolvedValue({ status: "rejected" });
      const app = await makeApp();
      const res = await request(app)
        .post("/api/collection-intelligence/payment-chaser/drafts/d1/reject")
        .set("Authorization", `Bearer ${tokenFor("md")}`);
      expect(res.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/collection-intelligence/payment-chaser/drafts/d1/reject", {
        role: "md",
        username: "test_md",
      });
    });

    it("desk3 cannot reject a draft — md only", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/collection-intelligence/payment-chaser/drafts/d1/reject")
        .set("Authorization", `Bearer ${tokenFor("desk3")}`);
      expect(res.status).toBe(403);
      expect(pyClientPost).not.toHaveBeenCalled();
    });

    it("desk3 cannot set a dispute flag — md only", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/collection-intelligence/payment-chaser/dispute-flag")
        .set("Authorization", `Bearer ${tokenFor("desk3")}`)
        .send({ client_name: "Acme Co", flagged: true });
      expect(res.status).toBe(403);
      expect(pyClientPost).not.toHaveBeenCalled();
    });

    it("md can set a dispute flag, with role/username from the real JWT", async () => {
      pyClientPost.mockResolvedValue({ customer_key: "acme co", flagged: true });
      const app = await makeApp();
      const res = await request(app)
        .post("/api/collection-intelligence/payment-chaser/dispute-flag")
        .set("Authorization", `Bearer ${tokenFor("md")}`)
        .send({ client_name: "Acme Co", flagged: true, reason: "disputed invoice", role: "desk3", username: "attacker" });
      expect(res.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/collection-intelligence/payment-chaser/dispute-flag", {
        role: "md",
        username: "test_md",
        client_name: "Acme Co",
        flagged: true,
        reason: "disputed invoice",
      });
    });

    it("rejects a blank client_name at the schema level", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/collection-intelligence/payment-chaser/dispute-flag")
        .set("Authorization", `Bearer ${tokenFor("md")}`)
        .send({ client_name: "", flagged: true });
      expect(res.status).toBe(400);
      expect(pyClientPost).not.toHaveBeenCalled();
    });

    it("desk3 can list dispute flags", async () => {
      pyClientGet.mockResolvedValue({ flags: [] });
      const app = await makeApp();
      const res = await request(app)
        .get("/api/collection-intelligence/payment-chaser/dispute-flags")
        .set("Authorization", `Bearer ${tokenFor("desk3")}`);
      expect(res.status).toBe(200);
      expect(pyClientGet).toHaveBeenCalledWith("/collection-intelligence/payment-chaser/dispute-flags", { role: "desk3" });
    });
  });
});

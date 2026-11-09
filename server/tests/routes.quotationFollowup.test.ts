import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 58 — Customer Follow-up & Quotation-to-Order Automation. Mounts
// the REAL router with pyClient mocked — no real FastAPI call, no real
// business data touched, no real customer message sent.

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: (...args: unknown[]) => pyClientGet(...args), post: (...args: unknown[]) => pyClientPost(...args) },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/quotationFollowup.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/quotation-followup", routes);
  app.use(errorHandler);
  return app;
}

describe("Quotation Follow-up routes — md/desk1/desk2 (Phase 58)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({});
    pyClientPost.mockResolvedValue({ status: "ok" });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/quotation-followup/dashboard");
    expect(res.status).toBe(401);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 403 for a role outside md/desk1/desk2 (e.g. desk4)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/quotation-followup/dashboard").set("Authorization", `Bearer ${tokenFor("desk4")}`);
    expect(res.status).toBe(403);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("desk1 can view the dashboard, with role forwarded from the real JWT", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/quotation-followup/dashboard").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(200);
    expect(pyClientGet).toHaveBeenCalledWith("/quotation-followup/dashboard", { role: "desk1" });
  });

  it("only md can trigger a manual sweep — desk1 is rejected even though desk1 can view the dashboard", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/quotation-followup/sweep").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("md can trigger a manual sweep", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/quotation-followup/sweep").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/quotation-followup/sweep", { role: "md", username: "test_md", triggered_by: "manual" });
  });

  it("creating a task sends role/username from the real JWT, never the request body", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/quotation-followup/tasks")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ customer_name: "Acme Ltd", assigned_to: "desk1_user", due_date: "2026-10-05", role: "md", username: "attacker" });

    expect(pyClientPost).toHaveBeenCalledWith(
      "/quotation-followup/tasks",
      expect.objectContaining({ role: "desk1", username: "test_desk1", customer_name: "Acme Ltd" })
    );
  });

  it("rejects task creation with a blank customer_name at the schema level", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation-followup/tasks")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ customer_name: "", assigned_to: "desk1", due_date: "2026-10-05" });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("rejects an invalid priority at the schema level", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation-followup/tasks")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ customer_name: "Acme", assigned_to: "desk1", due_date: "2026-10-05", priority: "URGENT" });
    expect(res.status).toBe(400);
  });

  it("converting a quotation requires a non-blank order_reference at the schema level", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation-followup/quotations/Q-1%2F09/convert")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ order_reference: "" });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("a real 409 (already converted) is forwarded correctly, not flattened to 500", async () => {
    pyClientPost.mockRejectedValue(
      Object.assign(new Error("Request failed with status code 409"), {
        response: { status: 409, data: { detail: "quote_no already converted" } },
      })
    );
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation-followup/quotations/Q-1%2F09/convert")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ order_reference: "INV-1" });
    expect(res.status).toBe(409);
    expect(res.body.error).toBe("quote_no already converted");
  });

  it("config updates are proxied with the real role/username, never accepting a spoofed one", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/quotation-followup/config")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ auto_task_creation_enabled: true, role: "desk1", username: "attacker" });
    expect(pyClientPost).toHaveBeenCalledWith(
      "/quotation-followup/config",
      expect.objectContaining({ role: "md", username: "test_md", auto_task_creation_enabled: true })
    );
  });

  it("updating a task status only accepts the real task state values", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation-followup/tasks/task_abc")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ status: "IN_PROGRESS" }); // not a real status
    expect(res.status).toBe(400);
  });

  it("fetching a quotation URL-encodes the quote_no (which contains a slash)", async () => {
    const app = await makeApp();
    await request(app).get("/api/quotation-followup/quotations/Q-1%2F09").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(pyClientGet).toHaveBeenCalledWith("/quotation-followup/quotations/Q-1%2F09", { role: "md" });
  });

  // MASTER TASK v3, Part 8 — Tender & Quotation Agent, draft mode only.
  describe("draft-followups / queue-followup-drafts", () => {
    it("desk1 can preview drafts (read-only)", async () => {
      pyClientGet.mockResolvedValue({ status: "OK", drafts: [{ quote_no: "Q1", client_name: "Acme Co", subject: "s", body: "b" }] });
      const app = await makeApp();
      const res = await request(app).get("/api/quotation-followup/draft-followups").set("Authorization", `Bearer ${tokenFor("desk1")}`);
      expect(res.status).toBe(200);
      expect(res.body.drafts[0].quote_no).toBe("Q1");
      expect(pyClientGet).toHaveBeenCalledWith("/quotation-followup/draft-followups", { role: "desk1" });
    });

    it("md can queue the drafts to the TEST MODE outbox", async () => {
      pyClientPost.mockResolvedValue({ status: "OK", queued: [{ quote_no: "Q1", client_name: "Acme Co", outbox_id: "xyz" }] });
      const app = await makeApp();
      const res = await request(app).post("/api/quotation-followup/queue-followup-drafts").set("Authorization", `Bearer ${tokenFor("md")}`);
      expect(res.status).toBe(200);
      expect(res.body.queued[0].outbox_id).toBe("xyz");
      expect(pyClientPost).toHaveBeenCalledWith("/quotation-followup/queue-followup-drafts?role=md", {});
    });

    it("an unauthorized role is rejected before the route handler ever runs", async () => {
      const app = await makeApp();
      const res = await request(app).get("/api/quotation-followup/draft-followups").set("Authorization", `Bearer ${tokenFor("desk3")}`);
      expect(res.status).toBe(403);
      expect(pyClientGet).not.toHaveBeenCalled();
    });
  });
});

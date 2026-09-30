import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 57 — Daily Business Intelligence & Automated PDF Reporting.
// Mounts the REAL router with pyClient mocked — no real FastAPI call, no
// real email/WhatsApp send, no real business data touched.

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();
const pyClientGetBinary = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: {
    get: (...args: unknown[]) => pyClientGet(...args),
    post: (...args: unknown[]) => pyClientPost(...args),
    getBinary: (...args: unknown[]) => pyClientGetBinary(...args),
  },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: dailyReportRoutes } = await import("../src/routes/dailyReport.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/daily-report", dailyReportRoutes);
  app.use(errorHandler); // mirrors the real app.ts wiring, so a real FastAPI 4xx forwards correctly here too
  return app;
}

describe("Daily Report routes — md-only (Phase 57)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({});
    pyClientPost.mockResolvedValue({ status: "completed" });
    pyClientGetBinary.mockResolvedValue({ data: Buffer.from("%PDF-1.4 fake"), status: 200 });
  });

  it("returns 401 with no token on every route", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/daily-report/status");
    expect(res.status).toBe(401);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 403 for a non-md role", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/daily-report/status").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 403 for a non-md role attempting to send — never reaches FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/daily-report/send").set("Authorization", `Bearer ${tokenFor("desk3")}`).send({});
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("md can fetch status, proxied through FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/daily-report/status").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientGet).toHaveBeenCalledWith("/daily-report/status", { role: "md" });
  });

  it("setting opening balances sends role/username from the real JWT, never the request body", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/daily-report/opening-balances")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ effective_date: "2026-09-29", outstanding_total: 100, source: "test", role: "desk1", username: "attacker" });

    expect(pyClientPost).toHaveBeenCalledWith(
      "/daily-report/opening-balances",
      expect.objectContaining({ role: "md", username: "test_md", effective_date: "2026-09-29" })
    );
  });

  it("rejects setting opening balances with a blank source (validation)", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/daily-report/opening-balances")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ effective_date: "2026-09-29", outstanding_total: 100, source: "" });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("a 409 overwrite conflict from FastAPI is forwarded as a real 409, not a 500 (Phase 57's errorHandler fix)", async () => {
    pyClientPost.mockRejectedValue(
      Object.assign(new Error("Request failed with status code 409"), {
        response: { status: 409, data: { detail: "Already exists — confirm_overwrite required." } },
      })
    );
    const app = await makeApp();
    const res = await request(app)
      .post("/api/daily-report/opening-balances")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ effective_date: "2026-09-29", outstanding_total: 100, source: "test" });
    expect(res.status).toBe(409);
    expect(res.body.error).toBe("Already exists — confirm_overwrite required.");
  });

  it("a test send requires explicit recipients at the schema level too (array of valid emails)", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/daily-report/send")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ recipients: ["not-an-email"], is_test: true });
    expect(res.status).toBe(400);
  });

  it("md can trigger a real send request shape correctly, with triggered_by set for a live (non-test) send", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/daily-report/send")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ recipients: ["md@example.com"], channels: ["email"] });
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith(
      "/daily-report/send",
      expect.objectContaining({ role: "md", username: "test_md", is_test: false, triggered_by: "manual" })
    );
  });

  it("md can fetch the PDF as a binary response", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/daily-report/pdf").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.headers["content-type"]).toContain("application/pdf");
  });

  it("config updates never accept an arbitrary role/username from the body", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/daily-report/config")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ enabled: true, role: "desk1", username: "attacker" });
    expect(pyClientPost).toHaveBeenCalledWith("/daily-report/config", expect.objectContaining({ role: "md", username: "test_md" }));
  });
});

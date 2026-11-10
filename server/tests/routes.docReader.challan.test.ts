import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// MASTER TASK v4, Phase 3 — Challan Vision OCR. Mounts the REAL router
// with pyClient/axios mocked — no real FastAPI call, no real file, no
// real network call to Claude.

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: (...args: unknown[]) => pyClientGet(...args), post: (...args: unknown[]) => pyClientPost(...args) },
}));

const axiosPost = vi.fn();
vi.mock("axios", () => ({
  default: { post: (...args: unknown[]) => axiosPost(...args), isAxiosError: () => true },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/docReader.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/doc-reader", routes);
  app.use(errorHandler);
  return app;
}

describe("docReader routes — payment chaser... Challan Vision OCR (Phase 3)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({});
    pyClientPost.mockResolvedValue({ status: "ok" });
    axiosPost.mockResolvedValue({ data: { draft_id: "d1", status: "draft" } });
  });

  describe("POST /extract-challan", () => {
    it("desk4 can upload a challan photo, role/username forwarded as real JWT identity", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/doc-reader/extract-challan")
        .set("Authorization", `Bearer ${tokenFor("desk4")}`)
        .attach("file", Buffer.from("fake jpeg bytes"), "scan.jpg");

      expect(res.status).toBe(200);
      expect(axiosPost).toHaveBeenCalledTimes(1);
      const [url] = axiosPost.mock.calls[0];
      expect(url).toContain("role=desk4");
      expect(url).toContain("username=test_desk4");
    });

    it("returns 400 with no file attached", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/doc-reader/extract-challan")
        .set("Authorization", `Bearer ${tokenFor("desk4")}`);
      expect(res.status).toBe(400);
      expect(axiosPost).not.toHaveBeenCalled();
    });

    it("desk1/desk2/desk3/md can also upload (same router-level roles plus desk4)", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/doc-reader/extract-challan")
        .set("Authorization", `Bearer ${tokenFor("md")}`)
        .attach("file", Buffer.from("x"), "scan.jpg");
      expect(res.status).toBe(200);
    });

    it("an unauthenticated request is rejected before any upload is processed", async () => {
      const app = await makeApp();
      const res = await request(app).post("/api/doc-reader/extract-challan").attach("file", Buffer.from("x"), "scan.jpg");
      expect(res.status).toBe(401);
      expect(axiosPost).not.toHaveBeenCalled();
    });
  });

  describe("GET /challan-drafts", () => {
    it("desk4 can list drafts with an optional status filter", async () => {
      pyClientGet.mockResolvedValue({ drafts: [] });
      const app = await makeApp();
      const res = await request(app)
        .get("/api/doc-reader/challan-drafts?status=draft")
        .set("Authorization", `Bearer ${tokenFor("desk4")}`);
      expect(res.status).toBe(200);
      expect(pyClientGet).toHaveBeenCalledWith("/doc-reader/challan-drafts", { role: "desk4", status: "draft" });
    });
  });

  describe("GET /challan-drafts/:draftId", () => {
    it("desk4 can fetch one draft", async () => {
      pyClientGet.mockResolvedValue({ draft_id: "d1" });
      const app = await makeApp();
      const res = await request(app).get("/api/doc-reader/challan-drafts/d1").set("Authorization", `Bearer ${tokenFor("desk4")}`);
      expect(res.status).toBe(200);
      expect(pyClientGet).toHaveBeenCalledWith("/doc-reader/challan-drafts/d1", { role: "desk4" });
    });
  });

  describe("POST /challan-drafts/:draftId/approve", () => {
    it("forwards entries with role/username from the real JWT, never the body", async () => {
      pyClientPost.mockResolvedValue({ status: "approved" });
      const app = await makeApp();
      const res = await request(app)
        .post("/api/doc-reader/challan-drafts/d1/approve")
        .set("Authorization", `Bearer ${tokenFor("desk4")}`)
        .send({
          role: "md",
          username: "attacker",
          entries: [{ date: "2026-11-05", product: "OMEGA 77 5KG", client_name: "ABC Corp", qty_dispatched: 10 }],
        });
      expect(res.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/doc-reader/challan-drafts/d1/approve", {
        role: "desk4",
        username: "test_desk4",
        entries: [{ date: "2026-11-05", category: "", product: "OMEGA 77 5KG", client_name: "ABC Corp", place: "", qty_dispatched: 10, invoice_no: "", courier: "", docket_no: "", remarks: "" }],
      });
    });

    it("rejects an empty entries array at the schema level", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/doc-reader/challan-drafts/d1/approve")
        .set("Authorization", `Bearer ${tokenFor("desk4")}`)
        .send({ entries: [] });
      expect(res.status).toBe(400);
      expect(pyClientPost).not.toHaveBeenCalled();
    });

    it("rejects a non-positive qty_dispatched at the schema level", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/doc-reader/challan-drafts/d1/approve")
        .set("Authorization", `Bearer ${tokenFor("desk4")}`)
        .send({ entries: [{ date: "2026-11-05", product: "p", client_name: "c", qty_dispatched: 0 }] });
      expect(res.status).toBe(400);
      expect(pyClientPost).not.toHaveBeenCalled();
    });

    it("a real 409 (already decided) is forwarded correctly", async () => {
      pyClientPost.mockRejectedValue(
        Object.assign(new Error("Request failed with status code 409"), {
          response: { status: 409, data: { detail: "draft 'd1' was already decided ('approved')" } },
        })
      );
      const app = await makeApp();
      const res = await request(app)
        .post("/api/doc-reader/challan-drafts/d1/approve")
        .set("Authorization", `Bearer ${tokenFor("desk4")}`)
        .send({ entries: [{ date: "2026-11-05", product: "p", client_name: "c", qty_dispatched: 1 }] });
      expect(res.status).toBe(409);
    });
  });

  describe("POST /challan-drafts/:draftId/reject", () => {
    it("rejects a draft with role/username from the real JWT", async () => {
      pyClientPost.mockResolvedValue({ status: "rejected" });
      const app = await makeApp();
      const res = await request(app)
        .post("/api/doc-reader/challan-drafts/d1/reject")
        .set("Authorization", `Bearer ${tokenFor("desk4")}`);
      expect(res.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/doc-reader/challan-drafts/d1/reject", { role: "desk4", username: "test_desk4" });
    });
  });
});

import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// MASTER TASK v4, Phase 4 — Tender Parser. Mounts the REAL router with
// pyClient/axios mocked — no real FastAPI call, no real file, no real
// network call to Claude.

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();
const pyClientDelete = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: {
    get: (...args: unknown[]) => pyClientGet(...args),
    post: (...args: unknown[]) => pyClientPost(...args),
    delete: (...args: unknown[]) => pyClientDelete(...args),
  },
}));

const axiosPost = vi.fn();
vi.mock("axios", () => ({
  default: { post: (...args: unknown[]) => axiosPost(...args), isAxiosError: () => true },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/tender.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/tender", routes);
  app.use(errorHandler);
  return app;
}

describe("Tender Parser routes (Phase 4) — md/desk2", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({});
    pyClientPost.mockResolvedValue({ status: "ok" });
    axiosPost.mockResolvedValue({ data: { draft_id: "d1", status: "draft" } });
  });

  describe("POST /parse", () => {
    it("desk2 can upload a tender PDF, role/username forwarded as real JWT identity", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/tender/parse")
        .set("Authorization", `Bearer ${tokenFor("desk2")}`)
        .attach("file", Buffer.from("fake pdf bytes"), "tender.pdf");

      expect(res.status).toBe(200);
      expect(axiosPost).toHaveBeenCalledTimes(1);
      const [url] = axiosPost.mock.calls[0];
      expect(url).toContain("role=desk2");
      expect(url).toContain("username=test_desk2");
    });

    it("returns 400 with no file attached", async () => {
      const app = await makeApp();
      const res = await request(app).post("/api/tender/parse").set("Authorization", `Bearer ${tokenFor("desk2")}`);
      expect(res.status).toBe(400);
      expect(axiosPost).not.toHaveBeenCalled();
    });

    it("a non-md/desk2 role is rejected before any upload is processed", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/tender/parse")
        .set("Authorization", `Bearer ${tokenFor("desk1")}`)
        .attach("file", Buffer.from("x"), "tender.pdf");
      expect(res.status).toBe(403);
      expect(axiosPost).not.toHaveBeenCalled();
    });
  });

  describe("GET /drafts", () => {
    it("desk2 can list drafts with an optional status filter", async () => {
      pyClientGet.mockResolvedValue({ drafts: [] });
      const app = await makeApp();
      const res = await request(app)
        .get("/api/tender/drafts?status=draft")
        .set("Authorization", `Bearer ${tokenFor("desk2")}`);
      expect(res.status).toBe(200);
      expect(pyClientGet).toHaveBeenCalledWith("/tender/drafts", { role: "desk2", status: "draft" });
    });
  });

  describe("GET /drafts/:draftId", () => {
    it("fetches one draft", async () => {
      pyClientGet.mockResolvedValue({ draft_id: "d1" });
      const app = await makeApp();
      const res = await request(app).get("/api/tender/drafts/d1").set("Authorization", `Bearer ${tokenFor("md")}`);
      expect(res.status).toBe(200);
      expect(pyClientGet).toHaveBeenCalledWith("/tender/drafts/d1", { role: "md" });
    });
  });

  describe("POST /drafts/:draftId/approve", () => {
    it("forwards the entry with role/username from the real JWT, never the body", async () => {
      pyClientPost.mockResolvedValue({ status: "approved" });
      const app = await makeApp();
      const res = await request(app)
        .post("/api/tender/drafts/d1/approve")
        .set("Authorization", `Bearer ${tokenFor("desk2")}`)
        .send({ offer_no: "OFFER-001", client_name: "Acme Corp", role: "md", username: "attacker" });

      expect(res.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/tender/drafts/d1/approve", {
        role: "desk2",
        username: "test_desk2",
        entry: { offer_no: "OFFER-001", client_name: "Acme Corp" },
      });
    });

    it("rejects a missing client_name at the schema level (same existing savedTenderEntry schema)", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/tender/drafts/d1/approve")
        .set("Authorization", `Bearer ${tokenFor("desk2")}`)
        .send({ offer_no: "OFFER-001" });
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
        .post("/api/tender/drafts/d1/approve")
        .set("Authorization", `Bearer ${tokenFor("desk2")}`)
        .send({ offer_no: "OFFER-001", client_name: "Acme Corp" });
      expect(res.status).toBe(409);
    });
  });

  describe("POST /drafts/:draftId/reject", () => {
    it("rejects a draft with role/username from the real JWT", async () => {
      pyClientPost.mockResolvedValue({ status: "rejected" });
      const app = await makeApp();
      const res = await request(app).post("/api/tender/drafts/d1/reject").set("Authorization", `Bearer ${tokenFor("desk2")}`);
      expect(res.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/tender/drafts/d1/reject", { role: "desk2", username: "test_desk2" });
    });
  });

  describe("GET /deadlines/upcoming", () => {
    it("desk2 can view upcoming deadlines", async () => {
      pyClientGet.mockResolvedValue({ upcoming: [] });
      const app = await makeApp();
      const res = await request(app).get("/api/tender/deadlines/upcoming").set("Authorization", `Bearer ${tokenFor("desk2")}`);
      expect(res.status).toBe(200);
      expect(pyClientGet).toHaveBeenCalledWith("/tender/deadlines/upcoming", { role: "desk2" });
    });

    it("a non-md/desk2 role is rejected", async () => {
      const app = await makeApp();
      const res = await request(app).get("/api/tender/deadlines/upcoming").set("Authorization", `Bearer ${tokenFor("desk1")}`);
      expect(res.status).toBe(403);
      expect(pyClientGet).not.toHaveBeenCalled();
    });
  });
});

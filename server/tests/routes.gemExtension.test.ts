import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// MASTER TASK v4, Phase 5 — GeM Chrome Extension backend. Mounts the
// REAL router with pyClient mocked — no real FastAPI call.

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

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/gemExtension.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/gem-extension", routes);
  app.use(errorHandler);
  return app;
}

describe("GeM Extension routes (Phase 5)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({ keywords: [] });
    pyClientPost.mockResolvedValue({ status: "ok" });
    pyClientDelete.mockResolvedValue({ status: "ok" });
  });

  describe("GET /keywords", () => {
    it("is public — no token required (a content script has no login session)", async () => {
      const app = await makeApp();
      const res = await request(app).get("/api/gem-extension/keywords");
      expect(res.status).toBe(200);
      expect(pyClientGet).toHaveBeenCalledWith("/gem-extension/keywords");
    });
  });

  describe("POST /keywords", () => {
    it("returns 401 with no token", async () => {
      const app = await makeApp();
      const res = await request(app).post("/api/gem-extension/keywords").send({ keyword: "steam trap" });
      expect(res.status).toBe(401);
      expect(pyClientPost).not.toHaveBeenCalled();
    });

    it("rejects a non-md role", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/gem-extension/keywords")
        .set("Authorization", `Bearer ${tokenFor("desk2")}`)
        .send({ keyword: "steam trap" });
      expect(res.status).toBe(403);
      expect(pyClientPost).not.toHaveBeenCalled();
    });

    it("md can add a keyword, with role/username from the real JWT", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/gem-extension/keywords")
        .set("Authorization", `Bearer ${tokenFor("md")}`)
        .send({ keyword: "steam trap", role: "desk2", username: "attacker" });
      expect(res.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/gem-extension/keywords", { role: "md", username: "test_md", keyword: "steam trap" });
    });

    it("rejects a blank keyword at the schema level", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/gem-extension/keywords")
        .set("Authorization", `Bearer ${tokenFor("md")}`)
        .send({ keyword: "" });
      expect(res.status).toBe(400);
      expect(pyClientPost).not.toHaveBeenCalled();
    });
  });

  describe("DELETE /keywords/:keyword", () => {
    it("md can remove a keyword", async () => {
      const app = await makeApp();
      const res = await request(app).delete("/api/gem-extension/keywords/grease").set("Authorization", `Bearer ${tokenFor("md")}`);
      expect(res.status).toBe(200);
      expect(pyClientDelete).toHaveBeenCalledWith("/gem-extension/keywords/grease?role=md");
    });

    it("rejects a non-md role", async () => {
      const app = await makeApp();
      const res = await request(app).delete("/api/gem-extension/keywords/grease").set("Authorization", `Bearer ${tokenFor("desk2")}`);
      expect(res.status).toBe(403);
      expect(pyClientDelete).not.toHaveBeenCalled();
    });
  });

  describe("POST /leads", () => {
    it("desk2 can capture a lead, with role/username from the real JWT", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/gem-extension/leads")
        .set("Authorization", `Bearer ${tokenFor("desk2")}`)
        .send({ offer_no: "GEM/1", client_name: "ABC Corp", link: "https://bidplus.gem.gov.in/x", role: "md", username: "attacker" });
      expect(res.status).toBe(200);
      expect(pyClientPost).toHaveBeenCalledWith("/gem-extension/leads", {
        role: "desk2",
        username: "test_desk2",
        offer_no: "GEM/1",
        client_name: "ABC Corp",
        items_summary: "",
        link: "https://bidplus.gem.gov.in/x",
        category: undefined,
        validity: undefined,
      });
    });

    it("a desk1 user cannot capture a lead", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/gem-extension/leads")
        .set("Authorization", `Bearer ${tokenFor("desk1")}`)
        .send({ offer_no: "GEM/1", client_name: "ABC Corp" });
      expect(res.status).toBe(403);
      expect(pyClientPost).not.toHaveBeenCalled();
    });

    it("rejects a missing client_name at the schema level", async () => {
      const app = await makeApp();
      const res = await request(app)
        .post("/api/gem-extension/leads")
        .set("Authorization", `Bearer ${tokenFor("md")}`)
        .send({ offer_no: "GEM/1" });
      expect(res.status).toBe(400);
      expect(pyClientPost).not.toHaveBeenCalled();
    });
  });

  describe("GET /leads", () => {
    it("md/desk2 can list leads", async () => {
      pyClientGet.mockResolvedValue({ leads: [] });
      const app = await makeApp();
      const res = await request(app).get("/api/gem-extension/leads").set("Authorization", `Bearer ${tokenFor("desk2")}`);
      expect(res.status).toBe(200);
      expect(pyClientGet).toHaveBeenCalledWith("/gem-extension/leads", { role: "desk2" });
    });
  });
});

import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 68 production audit (S4) — POST /tender/saved and POST /tender/awarded
// previously had zero schema validation at this layer (req.body was passed
// straight through to pyClient.post). Scoped to just these two routes'
// new validation, not a retroactive audit of the whole router — the
// existing role gate (md/desk2) was already correct and is only
// re-confirmed here, not changed.

const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: (...args: unknown[]) => pyClientPost(...args), get: vi.fn(), delete: vi.fn() },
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

const VALID_SAVED_TENDER = { offer_no: "OFFER-001", client_name: "Acme Corp", tender_value: 50000, status: "Pending" };
const VALID_AWARDED_TENDER = { offer_no: "OFFER-002", awarded_value: 75000, po_no: "PO-99" };

describe("POST /api/tender/saved", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/tender/saved").send(VALID_SAVED_TENDER);
    expect(res.status).toBe(401);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("returns 403 for a role outside md/desk2", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/tender/saved").set("Authorization", `Bearer ${tokenFor("desk1")}`).send(VALID_SAVED_TENDER);
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("rejects a request missing client_name with 400, never reaching FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tender/saved")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ offer_no: "OFFER-001" });
    expect(res.status).toBe(400);
    expect(res.body.error).toBe("Validation failed");
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("rejects a request missing offer_no with 400", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tender/saved")
      .set("Authorization", `Bearer ${tokenFor("desk2")}`)
      .send({ client_name: "Acme Corp" });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("accepts a real-shaped valid entry and forwards it to FastAPI unchanged", async () => {
    pyClientPost.mockResolvedValue({ status: "ok" });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tender/saved")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send(VALID_SAVED_TENDER);
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/tender/saved", expect.objectContaining(VALID_SAVED_TENDER));
  });
});

describe("POST /api/tender/awarded", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/tender/awarded").send(VALID_AWARDED_TENDER);
    expect(res.status).toBe(401);
  });

  it("returns 403 for a role outside md/desk2", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/tender/awarded").set("Authorization", `Bearer ${tokenFor("desk4")}`).send(VALID_AWARDED_TENDER);
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("rejects a request missing offer_no with 400, never reaching FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tender/awarded")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ po_no: "PO-99" });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("accepts a real-shaped valid entry and forwards it to FastAPI unchanged", async () => {
    pyClientPost.mockResolvedValue({ status: "ok" });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tender/awarded")
      .set("Authorization", `Bearer ${tokenFor("desk2")}`)
      .send(VALID_AWARDED_TENDER);
    expect(res.status).toBe(200);
    expect(pyClientPost).toHaveBeenCalledWith("/tender/awarded", expect.objectContaining(VALID_AWARDED_TENDER));
  });
});

import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Desk ownership for the Tender/Awarded module — THE FINAL ACCESS
// MATRIX, urgent fix 2026-12-03. The whole router used to be
// requireRole("md","desk2"), which blocked desk1 from EVERYTHING here —
// so Lijo could not reach the Awarded list at all. A later same-day
// revision fixed the three Awarded reads but NOT the tender-tracking
// reads, which is Bug 2: the sidebar's own "Awarded" link already used a
// desk1-inclusive role list, but the /tender PAGE's own RequireRole did
// not, so clicking it still landed on /unavailable. `deskReaders`
// (md,desk2,desk1) now covers every tender-tracking AND Awarded GET.
//
// This file asserts the Express half per desk. FastAPI enforces the same
// matrix again via agent_core.portal.permissions (defense in depth) and
// both are checked against docs/permissions_matrix.json by
// tests/test_portal_permissions_contract.py and next-app/tests/
// role-permissions-contract.test.ts.

const pyGet = vi.fn();
const pyPost = vi.fn();
const pyDelete = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: {
    get: (...args: unknown[]) => pyGet(...args),
    post: (...args: unknown[]) => pyPost(...args),
    delete: (...args: unknown[]) => pyDelete(...args),
    put: vi.fn(),
    postBinary: vi.fn(),
    putBinary: vi.fn(),
    getBinary: vi.fn(),
  },
}));

const cacheStore = new Map<string, unknown>();
vi.mock("../src/services/cache", () => ({
  getOrSet: vi.fn(async (key: string, _ttl: number, loader: () => Promise<unknown>) => {
    if (cacheStore.has(key)) return { value: cacheStore.get(key), hit: true };
    const value = await loader();
    cacheStore.set(key, value);
    return { value, hit: false };
  }),
  invalidate: vi.fn(),
}));

async function makeApp() {
  const { default: tenderRoutes } = await import("../src/routes/tender.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/tender", tenderRoutes);
  app.use(errorHandler);
  return app;
}

function tokenFor(role: string, username = `test_${role}`) {
  return signAccessToken({ username, role, name: `Test ${role}` });
}

const AWARD_BODY = { offer_no: "PWL/OFF/2026/001", awarded_value: 100000 };

beforeEach(() => {
  vi.clearAllMocks();
  cacheStore.clear();
});

describe("Awarded reads — desk1 (Lijo) must be able to see Mani's entries", () => {
  const readEndpoints = ["/api/tender/awarded", "/api/tender/offer-options", "/api/tender/chain/PWL%2FOFF%2F2026%2F001"];

  it.each(readEndpoints)("desk1 can GET %s", async (path) => {
    pyGet.mockResolvedValue({ rows: [], options: [] });
    const app = await makeApp();
    const res = await request(app).get(path).set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(200);
  });

  it.each(readEndpoints)("desk2 can GET %s", async (path) => {
    pyGet.mockResolvedValue({ rows: [], options: [] });
    const app = await makeApp();
    const res = await request(app).get(path).set("Authorization", `Bearer ${tokenFor("desk2")}`);
    expect(res.status).toBe(200);
  });

  it.each(readEndpoints)("md can GET %s", async (path) => {
    pyGet.mockResolvedValue({ rows: [], options: [] });
    const app = await makeApp();
    const res = await request(app).get(path).set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
  });

  it.each(readEndpoints)("desk4 (Stock) is refused on %s", async (path) => {
    const app = await makeApp();
    const res = await request(app).get(path).set("Authorization", `Bearer ${tokenFor("desk4")}`);
    expect(res.status).toBe(403);
    expect(pyGet).not.toHaveBeenCalled();
  });

  it("desk3 (Accounts) is refused on Awarded — it only has Sales access", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/tender/awarded").set("Authorization", `Bearer ${tokenFor("desk3")}`);
    expect(res.status).toBe(403);
  });

  it("the real session role is forwarded so FastAPI can filter on it", async () => {
    pyGet.mockResolvedValue({ rows: [] });
    const app = await makeApp();
    await request(app).get("/api/tender/awarded").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(pyGet).toHaveBeenCalledWith("/tender/awarded", { role: "desk1" });
  });

  it("each role gets its own cache entry, never another desk's cached view", async () => {
    pyGet.mockImplementation(async (_url: string, params: { role: string }) => ({ rows: [{ only: params.role }] }));
    const app = await makeApp();
    const a = await request(app).get("/api/tender/awarded").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    const b = await request(app).get("/api/tender/awarded").set("Authorization", `Bearer ${tokenFor("desk2")}`);
    expect(a.body.rows[0].only).toBe("desk1");
    expect(b.body.rows[0].only).toBe("desk2");
  });
});

describe("Awarded writes — desk2 (Mani) and md only", () => {
  it("desk2 can create an awarded entry", async () => {
    pyPost.mockResolvedValue({ status: "ok", linked_status_updated: ["quotation"] });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tender/awarded")
      .set("Authorization", `Bearer ${tokenFor("desk2", "mani")}`)
      .send(AWARD_BODY);
    expect(res.status).toBe(200);
  });

  it("desk1 (Lijo) CANNOT create an awarded entry even though they can read them", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tender/awarded")
      .set("Authorization", `Bearer ${tokenFor("desk1", "lijo")}`)
      .send(AWARD_BODY);
    expect(res.status).toBe(403);
    expect(pyPost).not.toHaveBeenCalled();
  });

  it.each(["desk3", "desk4"])("%s cannot create an awarded entry", async (role) => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tender/awarded")
      .set("Authorization", `Bearer ${tokenFor(role)}`)
      .send(AWARD_BODY);
    expect(res.status).toBe(403);
  });

  it("acting_role and actor are stamped from the session, never trusted from the body", async () => {
    pyPost.mockResolvedValue({ status: "ok" });
    const app = await makeApp();
    await request(app)
      .post("/api/tender/awarded")
      .set("Authorization", `Bearer ${tokenFor("desk2", "mani")}`)
      .send({ ...AWARD_BODY, acting_role: "md", actor: "somebody else" });

    expect(pyPost).toHaveBeenCalledWith(
      "/tender/awarded",
      expect.objectContaining({ acting_role: "desk2", actor: expect.stringContaining("mani") })
    );
  });

  it("the new Product and Service fields are forwarded, not dropped", async () => {
    pyPost.mockResolvedValue({ status: "ok" });
    const app = await makeApp();
    await request(app)
      .post("/api/tender/awarded")
      .set("Authorization", `Bearer ${tokenFor("desk2")}`)
      .send({
        ...AWARD_BODY,
        product_type: "OMEGA 51", quantity: "200", unit: "KG", delivery_date: "2026-12-20",
        validity_from: "2027-01-01", validity_to: "2027-12-31", type_of_audit: "Energy Audit", no_of_audits: "4",
      });

    expect(pyPost).toHaveBeenCalledWith(
      "/tender/awarded",
      expect.objectContaining({
        product_type: "OMEGA 51", quantity: "200", unit: "KG", delivery_date: "2026-12-20",
        validity_from: "2027-01-01", validity_to: "2027-12-31",
      })
    );
  });

  it("an already-awarded offer surfaces FastAPI's 409 message verbatim", async () => {
    pyPost.mockRejectedValue({
      response: { status: 409, data: { detail: "Offer number PWL/OFF/2026/001 is already awarded (P.O. PO-1, value 500). Only MD can replace an existing awarded entry." } },
    });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tender/awarded")
      .set("Authorization", `Bearer ${tokenFor("desk2")}`)
      .send(AWARD_BODY);
    expect(res.status).toBe(409);
    expect(res.body.detail).toContain("already awarded");
    expect(res.body.detail).toContain("Only MD can replace");
  });

  it("a non-JSON error body still answers instead of hanging", async () => {
    pyPost.mockRejectedValue({ response: { status: 500, data: Buffer.from("Internal Server Error") } });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tender/awarded")
      .set("Authorization", `Bearer ${tokenFor("desk2")}`)
      .send(AWARD_BODY);
    expect(res.status).toBe(500);
    expect(res.body.detail).toBe("Internal Server Error");
  });

  it("an offer_no is still required", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tender/awarded")
      .set("Authorization", `Bearer ${tokenFor("desk2")}`)
      .send({ awarded_value: 1 });
    expect(res.status).toBe(400);
    expect(pyPost).not.toHaveBeenCalled();
  });
});

describe("Tender tracking: reads widened to desk1 (Bug 2 fix, 2026-12-03); writes stay desk2 + md", () => {
  // Bug 2: Lijo's sidebar "Awarded" link landed on /unavailable because
  // the PAGE's own RequireRole (TENDER_ROLES) did not include desk1 even
  // though the sidebar's own role list did. The real fix is desk1 can now
  // open the whole /tender page, including these tender-TRACKING reads,
  // not just the Awarded sub-tab.
  it.each(["/api/tender/saved", "/api/tender/overview", "/api/tender/data", "/api/tender/years"])(
    "desk1 can now READ %s",
    async (path) => {
      pyGet.mockResolvedValue({ rows: [], years: [] });
      const app = await makeApp();
      const res = await request(app).get(path).set("Authorization", `Bearer ${tokenFor("desk1")}`);
      expect(res.status).toBe(200);
    }
  );

  it("desk1 is refused on POST /saved", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/tender/saved")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ offer_no: "X", client_name: "Y" });
    expect(res.status).toBe(403);
    expect(pyPost).not.toHaveBeenCalled();
  });

  it("desk1 is refused on DELETE /saved/:offerNo", async () => {
    const app = await makeApp();
    const res = await request(app)
      .delete("/api/tender/saved/X")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyDelete).not.toHaveBeenCalled();
  });

  it("dropdown data (/meta) is open to both desks — it is only states and codes", async () => {
    pyGet.mockResolvedValue({ states: [], state_codes: {} });
    const app = await makeApp();
    for (const role of ["desk1", "desk2", "md"]) {
      const res = await request(app).get("/api/tender/meta").set("Authorization", `Bearer ${tokenFor(role)}`);
      expect(res.status, role).toBe(200);
    }
  });
});

describe("authentication is still required at all", () => {
  it("no token is 401, not 403", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/tender/awarded");
    expect(res.status).toBe(401);
  });
});

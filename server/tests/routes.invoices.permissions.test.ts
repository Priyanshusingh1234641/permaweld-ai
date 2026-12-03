import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Desk ownership for Sales Invoices — THE FINAL ACCESS MATRIX, urgent
// fix 2026-12-03 (supersedes the narrower same-day version below, which
// is Bug 1: Mani's own "Save Invoice" 403'd because this module gave
// desk2 read-only access):
//   desk1 Sales  (Lijo) — create and edit
//   desk2 Tender (Mani) — ALSO create and edit now
//   desk3 Accounts      — read only, all invoices
//   desk4 Stock         — no access
//
// FastAPI enforces the same matrix again via agent_core.portal.
// permissions (covered by tests/test_portal_sales_invoices.py) and both
// are checked against docs/permissions_matrix.json by
// tests/test_portal_permissions_contract.py and next-app/tests/
// role-permissions-contract.test.ts.

const pyGet = vi.fn();
const pyPost = vi.fn();
const pyPut = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: {
    get: (...args: unknown[]) => pyGet(...args),
    post: (...args: unknown[]) => pyPost(...args),
    put: (...args: unknown[]) => pyPut(...args),
    delete: vi.fn(),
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
  const { default: invoiceRoutes } = await import("../src/routes/invoices.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/invoices", invoiceRoutes);
  app.use(errorHandler);
  return app;
}

function tokenFor(role: string, username = `test_${role}`) {
  return signAccessToken({ username, role, name: `Test ${role}` });
}

const VALID_INVOICE = {
  invoice_date: "2026-12-03",
  client_name: "JA Engineering",
  state: "Karnataka",
  items: [{ desc: "OMEGA 51", qty: 2, rate: 1000, unit: "KG" }],
  gst_rate: 18,
};

beforeEach(() => {
  vi.clearAllMocks();
  cacheStore.clear();
});

describe("invoice reads — desk2 and desk3 can look, desk4 cannot", () => {
  const readEndpoints = ["/api/invoices", "/api/invoices/meta", "/api/invoices/awarded", "/api/invoices/PWL%2FINV%2F2026%2F001"];

  it.each(["md", "desk1", "desk2", "desk3"])("%s can read the invoice list", async (role) => {
    pyGet.mockResolvedValue({ invoices: [] });
    const app = await makeApp();
    const res = await request(app).get("/api/invoices").set("Authorization", `Bearer ${tokenFor(role)}`);
    expect(res.status).toBe(200);
  });

  it.each(readEndpoints)("desk4 (Stock) is refused on %s", async (path) => {
    const app = await makeApp();
    const res = await request(app).get(path).set("Authorization", `Bearer ${tokenFor("desk4")}`);
    expect(res.status).toBe(403);
    expect(pyGet).not.toHaveBeenCalled();
  });

  it("the real session role is forwarded so FastAPI can scope the list", async () => {
    pyGet.mockResolvedValue({ invoices: [] });
    const app = await makeApp();
    await request(app).get("/api/invoices").set("Authorization", `Bearer ${tokenFor("desk2")}`);
    expect(pyGet).toHaveBeenCalledWith("/invoices", { role: "desk2" });
  });

  it("each role gets its own cache entry, never another desk's scoped view", async () => {
    pyGet.mockImplementation(async (_url: string, params: { role: string }) => ({ invoices: [{ only: params.role }] }));
    const app = await makeApp();
    const a = await request(app).get("/api/invoices").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    const b = await request(app).get("/api/invoices").set("Authorization", `Bearer ${tokenFor("desk2")}`);
    expect(a.body.invoices[0].only).toBe("desk1");
    expect(b.body.invoices[0].only).toBe("desk2");
  });

  it("the next-number endpoint is for writers only", async () => {
    pyGet.mockResolvedValue({ invoice_no: "PWL/INV/2026/001" });
    const app = await makeApp();
    expect((await request(app).get("/api/invoices/next-number").set("Authorization", `Bearer ${tokenFor("desk1")}`)).status).toBe(200);
    expect((await request(app).get("/api/invoices/next-number").set("Authorization", `Bearer ${tokenFor("desk3")}`)).status).toBe(403);
  });

  it("/meta and /awarded are not swallowed by the :invoiceNo route", async () => {
    pyGet.mockResolvedValue({ states: [], rows: [] });
    const app = await makeApp();
    await request(app).get("/api/invoices/meta").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(pyGet).toHaveBeenCalledWith("/invoices/meta");

    pyGet.mockClear();
    await request(app).get("/api/invoices/awarded").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(pyGet).toHaveBeenCalledWith("/invoices/awarded", { role: "desk1" });
  });
});

describe("invoice writes — desk1 (Lijo) and desk2 (Mani) and md", () => {
  it.each(["desk1", "desk2"])("%s can create an invoice", async (role) => {
    pyPost.mockResolvedValue({ invoice_no: "PWL/INV/2026/001", grand_total: 2360 });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/invoices")
      .set("Authorization", `Bearer ${tokenFor(role, "lijo")}`)
      .send(VALID_INVOICE);
    expect(res.status).toBe(200);
  });

  // Bug 1, urgent fix 2026-12-03: this used to be md/desk1 only, so
  // Mani's (desk2) own "Save Invoice" 403'd — and the frontend's
  // describeError() then mislabelled that 403 as a VIEW permission
  // failure on top (see next-app/tests/describe-error.test.ts).
  it.each(["desk3", "desk4"])("%s cannot create an invoice", async (role) => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/invoices")
      .set("Authorization", `Bearer ${tokenFor(role)}`)
      .send(VALID_INVOICE);
    expect(res.status).toBe(403);
    expect(pyPost).not.toHaveBeenCalled();
  });

  it("acting_role and actor are stamped from the session, never the body", async () => {
    pyPost.mockResolvedValue({ invoice_no: "X", grand_total: 1 });
    const app = await makeApp();
    await request(app)
      .post("/api/invoices")
      .set("Authorization", `Bearer ${tokenFor("desk1", "lijo")}`)
      .send({ ...VALID_INVOICE, acting_role: "md", actor: "somebody else" });

    expect(pyPost).toHaveBeenCalledWith(
      "/invoices",
      expect.objectContaining({ acting_role: "desk1", actor: expect.stringContaining("lijo") })
    );
  });

  it("every new field Mani asked for is forwarded, not dropped", async () => {
    pyPost.mockResolvedValue({ invoice_no: "X", grand_total: 1 });
    const app = await makeApp();
    await request(app)
      .post("/api/invoices")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({
        ...VALID_INVOICE,
        address: "Peenya", city: "Bengaluru", pincode: "560058", state_code: "29",
        client_gstin: "29AADCP6488R1Z9", po_no: "PO-1", po_date: "2026-11-30",
        type_of_supply: "OMEGA 51", offer_no: "Q-360/12/2026",
        apply_gst: false, payment_status: "Partly paid", paid_amount: 500, paid_date: "2026-12-10",
        items: [{ desc: "OMEGA 51", hsn: "34031900", qty: 2, rate: 1000, unit: "KG" }],
      });

    expect(pyPost).toHaveBeenCalledWith(
      "/invoices",
      expect.objectContaining({
        address: "Peenya", city: "Bengaluru", pincode: "560058",
        client_gstin: "29AADCP6488R1Z9", po_date: "2026-11-30",
        type_of_supply: "OMEGA 51", offer_no: "Q-360/12/2026",
        apply_gst: false, payment_status: "Partly paid", paid_amount: 500,
        items: [expect.objectContaining({ hsn: "34031900" })],
      })
    );
  });

  it("a duplicate invoice number surfaces FastAPI's 409 message verbatim", async () => {
    pyPost.mockRejectedValue({
      response: { status: 409, data: { detail: "Invoice number PWL/INV/2026/001 already exists (client 'Old Client', total 1000, saved 2026-10-01 10:00). Resubmit with confirm_duplicate=true to overwrite — stock will NOT be deducted again." } },
    });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/invoices")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send(VALID_INVOICE);
    expect(res.status).toBe(409);
    expect(res.body.detail).toContain("already exists");
    expect(res.body.detail).toContain("confirm_duplicate=true");
  });

  it("a non-JSON error body still answers instead of hanging", async () => {
    pyPost.mockRejectedValue({ response: { status: 500, data: Buffer.from("Internal Server Error") } });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/invoices")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send(VALID_INVOICE);
    expect(res.status).toBe(500);
    expect(res.body.detail).toBe("Internal Server Error");
  });

  it("an invoice with no items is refused before it reaches FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/invoices")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ ...VALID_INVOICE, items: [] });
    expect(res.status).toBe(400);
    expect(pyPost).not.toHaveBeenCalled();
  });
});

describe("payment status — its own route, writers only", () => {
  it("desk1 can update a payment status", async () => {
    pyPut.mockResolvedValue({ invoice_no: "PWL/INV/2026/001", payment_status: "Paid" });
    const app = await makeApp();
    const res = await request(app)
      .put("/api/invoices/PWL%2FINV%2F2026%2F001/payment")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ payment_status: "Paid", paid_amount: 2360, paid_date: "2026-12-10" });
    expect(res.status).toBe(200);
    expect(pyPut).toHaveBeenCalledWith(
      "/invoices/PWL%2FINV%2F2026%2F001/payment",
      expect.objectContaining({ payment_status: "Paid", acting_role: "desk1" })
    );
  });

  // Bug 1, urgent fix 2026-12-03: desk2 (Mani) now writes Sales Invoices
  // too, same as desk1 — this includes updating a payment status.
  it("desk2 can also update a payment status now", async () => {
    pyPut.mockResolvedValue({ invoice_no: "PWL/INV/2026/001", payment_status: "Paid" });
    const app = await makeApp();
    const res = await request(app)
      .put("/api/invoices/PWL%2FINV%2F2026%2F001/payment")
      .set("Authorization", `Bearer ${tokenFor("desk2")}`)
      .send({ payment_status: "Paid" });
    expect(res.status).toBe(200);
  });

  it.each(["desk3", "desk4"])("%s cannot update a payment status", async (role) => {
    const app = await makeApp();
    const res = await request(app)
      .put("/api/invoices/PWL%2FINV%2F2026%2F001/payment")
      .set("Authorization", `Bearer ${tokenFor(role)}`)
      .send({ payment_status: "Paid" });
    expect(res.status).toBe(403);
    expect(pyPut).not.toHaveBeenCalled();
  });
});

describe("authentication is still required", () => {
  it("no token is 401, not 403", async () => {
    const app = await makeApp();
    expect((await request(app).get("/api/invoices")).status).toBe(401);
  });
});

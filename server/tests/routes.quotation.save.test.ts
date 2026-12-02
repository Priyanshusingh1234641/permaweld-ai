import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Regression tests for the 2026-12-02 quotation save/edit rework:
//   - desk1/desk2 reported editing a quotation always opened a brand-new
//     one instead of saving over it, and saved_by was never the real
//     logged-in user, so a desk's own quotations never showed up again
//     under their "my past quotations" filter.
//   - Fix: POST /save + PUT /:quoteNo/save (no PDF, "draft") alongside
//     POST /generate + PUT /:quoteNo (with PDF, "final"); saved_by and
//     the new acting_role/actor identity fields are always stamped from
//     the authenticated session, never trusted from the client; GET
//     /history is now filtered server-side by that same real role.

const pyGet = vi.fn();
const pyPost = vi.fn();
const pyPut = vi.fn();
const pyPostBinary = vi.fn();
const pyPutBinary = vi.fn();
const pyGetBinary = vi.fn();
const pyDelete = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: {
    get: (...args: unknown[]) => pyGet(...args),
    post: (...args: unknown[]) => pyPost(...args),
    put: (...args: unknown[]) => pyPut(...args),
    delete: (...args: unknown[]) => pyDelete(...args),
    postBinary: (...args: unknown[]) => pyPostBinary(...args),
    putBinary: (...args: unknown[]) => pyPutBinary(...args),
    getBinary: (...args: unknown[]) => pyGetBinary(...args),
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
  const { default: quotationRoutes } = await import("../src/routes/quotation.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/quotation", quotationRoutes);
  app.use(errorHandler);
  return app;
}

function tokenFor(role: string, username = `test_${role}`, name = `Test ${role}`) {
  return signAccessToken({ username, role, name });
}

const VALID_BODY = {
  category: "Product",
  client: { name: "ACME LTD" },
  items: [{ qty: 1, rate: 100 }],
};

beforeEach(() => {
  vi.clearAllMocks();
  cacheStore.clear();
});

describe("POST /quotation/generate — identity is always the real session, never the client", () => {
  it("stamps saved_by/acting_role with the authenticated user's own role, ignoring any client-supplied value", async () => {
    pyPostBinary.mockResolvedValue({ data: Buffer.from("pdf"), headers: { "content-disposition": "attachment" } });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation/generate")
      .set("Authorization", `Bearer ${tokenFor("desk1", "priyanshu")}`)
      .send({ ...VALID_BODY, saved_by: "md" }); // must be overridden, not trusted
    expect(res.status).toBe(200);
    expect(pyPostBinary).toHaveBeenCalledWith(
      "/quotation/generate",
      expect.objectContaining({ saved_by: "desk1", acting_role: "desk1", actor: expect.stringContaining("priyanshu") })
    );
  });

  it("desk2 gets desk2 stamped, not desk1's value from some other request", async () => {
    pyPostBinary.mockResolvedValue({ data: Buffer.from("pdf"), headers: { "content-disposition": "attachment" } });
    const app = await makeApp();
    const res = await request(app).post("/api/quotation/generate").set("Authorization", `Bearer ${tokenFor("desk2")}`).send(VALID_BODY);
    expect(res.status).toBe(200);
    expect(pyPostBinary).toHaveBeenCalledWith("/quotation/generate", expect.objectContaining({ saved_by: "desk2", acting_role: "desk2" }));
  });
});

describe("POST /quotation/save — Save Quotation, no PDF, draft", () => {
  it("is more lenient than /generate: an empty items array is accepted (a draft, not a document)", async () => {
    pyPost.mockResolvedValue({ quote_no: "Q-200/12/2026", status: "draft", grand_total: 0 });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation/save")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ client: { name: "Incomplete Co" }, items: [] });
    expect(res.status).toBe(200);
    expect(res.body).toEqual({ quote_no: "Q-200/12/2026", status: "draft", grand_total: 0 });
    expect(pyPost).toHaveBeenCalledWith("/quotation/save", expect.objectContaining({ saved_by: "desk1", acting_role: "desk1" }));
  });

  it("still requires a client name", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation/save")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ client: { name: "" }, items: [] });
    expect(res.status).toBe(400);
    expect(pyPost).not.toHaveBeenCalled();
  });
});

describe("PUT /quotation/:quoteNo/save — Save Changes, no PDF, draft — tried before PUT /:quoteNo", () => {
  it("forwards to pyClient.put against .../save, never putBinary", async () => {
    pyPut.mockResolvedValue({ quote_no: "Q-170/11/2026", status: "draft", grand_total: 1180 });
    const app = await makeApp();
    const res = await request(app)
      .put("/api/quotation/Q-170%2F11%2F2026/save")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send(VALID_BODY);
    expect(res.status).toBe(200);
    expect(res.body.status).toBe("draft");
    expect(pyPut).toHaveBeenCalledWith("/quotation/Q-170%2F11%2F2026/save", expect.objectContaining({ acting_role: "desk1" }));
    expect(pyPutBinary).not.toHaveBeenCalled();
  });

  it("a FastAPI 403 (editing another desk's quotation) is forwarded verbatim, not flattened to 500", async () => {
    pyPut.mockRejectedValue({ response: { status: 403, data: { detail: "You can only view or edit your own quotations" } } });
    const app = await makeApp();
    const res = await request(app)
      .put("/api/quotation/Q-170%2F11%2F2026/save")
      .set("Authorization", `Bearer ${tokenFor("desk2")}`)
      .send(VALID_BODY);
    expect(res.status).toBe(403);
    expect(res.body.detail).toBe("You can only view or edit your own quotations");
  });
});

describe("PUT /quotation/:quoteNo — Generate PDF on an existing quotation", () => {
  it("401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).put("/api/quotation/Q-170%2F11%2F2026").send(VALID_BODY);
    expect(res.status).toBe(401);
  });

  it("403 for a role outside md/desk1/desk2", async () => {
    const app = await makeApp();
    const res = await request(app)
      .put("/api/quotation/Q-170%2F11%2F2026")
      .set("Authorization", `Bearer ${tokenFor("desk4")}`)
      .send(VALID_BODY);
    expect(res.status).toBe(403);
    expect(pyPutBinary).not.toHaveBeenCalled();
  });

  it("forwards to pyClient.putBinary against that exact quote_no with the real identity, returning the regenerated PDF", async () => {
    pyPutBinary.mockResolvedValue({
      data: Buffer.from("updated pdf"),
      headers: { "content-disposition": 'attachment; filename="Q.pdf"', "x-quote-no": "Q-170/11/2026" },
    });
    const app = await makeApp();
    const res = await request(app)
      .put("/api/quotation/Q-170%2F11%2F2026")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send(VALID_BODY);
    expect(res.status).toBe(200);
    expect(res.headers["content-type"]).toBe("application/pdf");
    expect(res.headers["x-quote-no"]).toBe("Q-170/11/2026");
    expect(pyPutBinary).toHaveBeenCalledWith(
      "/quotation/Q-170%2F11%2F2026",
      expect.objectContaining({ client: { name: "ACME LTD" }, acting_role: "desk1" })
    );
  });

  it("a FastAPI 404 (unknown quote_no) is forwarded verbatim, not flattened to 500", async () => {
    pyPutBinary.mockRejectedValue({ response: { status: 404, data: Buffer.from(JSON.stringify({ detail: "Quote not found" })) } });
    const app = await makeApp();
    const res = await request(app)
      .put("/api/quotation/Q-999%2F11%2F2026")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send(VALID_BODY);
    expect(res.status).toBe(404);
    expect(res.body.detail).toBe("Quote not found");
  });

  it("a FastAPI 403 (another desk's quotation) is forwarded verbatim, not flattened to 500", async () => {
    pyPutBinary.mockRejectedValue({ response: { status: 403, data: Buffer.from(JSON.stringify({ detail: "You can only view or edit your own quotations" })) } });
    const app = await makeApp();
    const res = await request(app)
      .put("/api/quotation/Q-170%2F11%2F2026")
      .set("Authorization", `Bearer ${tokenFor("desk2")}`)
      .send(VALID_BODY);
    expect(res.status).toBe(403);
    expect(res.body.detail).toBe("You can only view or edit your own quotations");
  });
});

// ---------------------------------------------------------------------------
// Editable quotation number + date (2026-12-02, tender desk blocker). This
// layer only passes them through and bounds their length — the format,
// uniqueness and renumbering rules live in FastAPI, which owns
// quote_log.json, so there is one authority on them instead of two copies.
// ---------------------------------------------------------------------------

describe("quote_no / quote_date pass-through", () => {
  it("forwards a desk-entered number and date on a create", async () => {
    pyPost.mockResolvedValue({ quote_no: "Q-120/05/2026", date: "2026-05-08", status: "draft", grand_total: 0, number_warning: null });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation/save")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ ...VALID_BODY, quote_no: "Q-120/05/2026", quote_date: "2026-05-08" });
    expect(res.status).toBe(200);
    expect(pyPost).toHaveBeenCalledWith("/quotation/save", expect.objectContaining({ quote_no: "Q-120/05/2026", quote_date: "2026-05-08" }));
  });

  it("forwards the NEW number on a renumbering edit while the URL still carries the old one", async () => {
    pyPut.mockResolvedValue({ quote_no: "Q-171/11/2026", date: "2026-11-20", status: "draft", grand_total: 1180, number_warning: null });
    const app = await makeApp();
    const res = await request(app)
      .put("/api/quotation/Q-170%2F11%2F2026/save")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ ...VALID_BODY, quote_no: "Q-171/11/2026" });
    expect(res.status).toBe(200);
    expect(res.body.quote_no).toBe("Q-171/11/2026");
    expect(pyPut).toHaveBeenCalledWith("/quotation/Q-170%2F11%2F2026/save", expect.objectContaining({ quote_no: "Q-171/11/2026" }));
  });

  it("an absurdly long number is rejected here before it ever reaches FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation/save")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ ...VALID_BODY, quote_no: "Q".repeat(200) });
    expect(res.status).toBe(400);
    expect(pyPost).not.toHaveBeenCalled();
  });

  it("a FastAPI 409 (duplicate number) is forwarded verbatim so the desk sees the real message", async () => {
    pyPost.mockRejectedValue({ response: { status: 409, data: { detail: "Quotation number Q-360/12/2026 already exists" } } });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation/save")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ ...VALID_BODY, quote_no: "Q-360/12/2026" });
    expect(res.status).toBe(409);
    expect(res.body.detail).toBe("Quotation number Q-360/12/2026 already exists");
  });

  it("a duplicate number on Generate PDF is forwarded verbatim too (the body is a Buffer on that path)", async () => {
    pyPostBinary.mockRejectedValue({
      response: { status: 409, data: Buffer.from(JSON.stringify({ detail: "Quotation number Q-360/12/2026 already exists" })) },
    });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation/generate")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ ...VALID_BODY, quote_no: "Q-360/12/2026" });
    expect(res.status).toBe(409);
    expect(res.body.detail).toBe("Quotation number Q-360/12/2026 already exists");
  });

  it("surfaces the non-blocking pattern note from a PDF response, which a Blob body can't carry", async () => {
    pyPutBinary.mockResolvedValue({
      data: Buffer.from("pdf"),
      headers: {
        "content-disposition": 'attachment; filename="Q.pdf"',
        "x-quote-no": "WEIRD ONE",
        "x-number-warning": "This number does not match the usual pattern (Q-<number>/MM/YYYY) - it has been saved as entered.",
      },
    });
    const app = await makeApp();
    const res = await request(app)
      .put("/api/quotation/Q-170%2F11%2F2026")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ ...VALID_BODY, quote_no: "WEIRD ONE" });
    expect(res.status).toBe(200);
    expect(res.headers["x-quote-no"]).toBe("WEIRD ONE");
    expect(res.headers["x-number-warning"]).toContain("does not match the usual pattern");
  });
});

// Found live during PART 0 verification, 2026-12-03: FastAPI only returns
// JSON for its own HTTPExceptions — an unhandled exception there comes back
// as the plain text "Internal Server Error". The unguarded JSON.parse in
// unwrapPyError threw INSIDE the catch block, so next() was never reached,
// no response was ever sent, and the caller hung until it timed out.
describe("a non-JSON error body from FastAPI still gets a response, never a hang", () => {
  it("DELETE forwards a plain-text 500 as JSON instead of hanging", async () => {
    pyDelete.mockRejectedValue({ response: { status: 500, data: Buffer.from("Internal Server Error") } });
    const app = await makeApp();
    const res = await request(app)
      .delete("/api/quotation/Q-170%2F11%2F2026")
      .set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(500);
    expect(res.body.detail).toBe("Internal Server Error");
  });

  it("the PDF path does the same for a plain-text error body", async () => {
    pyPostBinary.mockRejectedValue({ response: { status: 502, data: Buffer.from("Bad Gateway") } });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation/generate")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send(VALID_BODY);
    expect(res.status).toBe(502);
    expect(res.body.detail).toBe("Bad Gateway");
  });

  it("an empty error body still produces a usable message", async () => {
    pyPost.mockRejectedValue({ response: { status: 500, data: "" } });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation/save")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send(VALID_BODY);
    // An empty string is falsy, so this falls through to next(err) and the
    // shared error handler — the one thing that must never happen is a hang.
    expect(res.status).toBeGreaterThanOrEqual(500);
  });
});

describe("GET /quotation/history — filtered per the real session role, cached per role", () => {
  it("passes the real role through to FastAPI, never a client-suppliable value", async () => {
    pyGet.mockResolvedValue({ quotes: [{ quote_no: "Q-1" }] });
    const app = await makeApp();
    const res = await request(app).get("/api/quotation/history").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(200);
    expect(pyGet).toHaveBeenCalledWith("/quotation/history", { role: "desk1" });
  });

  it("desk1 and desk2 each get their own cache entry, not each other's cached response", async () => {
    pyGet.mockImplementation(async (_url: string, params: { role: string }) => ({ quotes: [{ quote_no: `only-${params.role}` }] }));
    const app = await makeApp();

    const desk1Res = await request(app).get("/api/quotation/history").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    const desk2Res = await request(app).get("/api/quotation/history").set("Authorization", `Bearer ${tokenFor("desk2")}`);

    expect(desk1Res.body.quotes[0].quote_no).toBe("only-desk1");
    expect(desk2Res.body.quotes[0].quote_no).toBe("only-desk2");
    expect(pyGet).toHaveBeenCalledTimes(2);
  });
});

describe("GET /quotation/download/:quoteNo and DELETE /quotation/:quoteNo — role forwarded for ownership", () => {
  it("download passes the real role as a query param", async () => {
    pyGetBinary.mockResolvedValue({ data: Buffer.from("pdf"), headers: { "content-disposition": "attachment" } });
    const app = await makeApp();
    const res = await request(app)
      .get("/api/quotation/download/Q-170%2F11%2F2026")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(200);
    expect(pyGetBinary).toHaveBeenCalledWith("/quotation/download/Q-170%2F11%2F2026", { role: "desk1" });
  });

  it("download forwards a FastAPI 403 verbatim", async () => {
    pyGetBinary.mockRejectedValue({ response: { status: 403, data: Buffer.from(JSON.stringify({ detail: "You can only view or edit your own quotations" })) } });
    const app = await makeApp();
    const res = await request(app)
      .get("/api/quotation/download/Q-170%2F11%2F2026")
      .set("Authorization", `Bearer ${tokenFor("desk2")}`);
    expect(res.status).toBe(403);
  });

  it("delete passes the real role as a query param", async () => {
    pyDelete.mockResolvedValue({ status: "ok" });
    const app = await makeApp();
    const res = await request(app)
      .delete("/api/quotation/Q-170%2F11%2F2026")
      .set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyDelete).toHaveBeenCalledWith("/quotation/Q-170%2F11%2F2026?role=md");
  });
});

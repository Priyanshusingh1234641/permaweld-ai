import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// MASTER TASK v4, Phase 1 — Smart RFQ Quote Agent routes added to
// quotation.routes.ts. Mounts the REAL router + REAL errorHandler with
// pyClient mocked, so real RBAC (draft: md/desk1/desk2 via the
// router-level gate already covering /generate etc.; approve/reject:
// md-only, enforced again here) is locked in with live supertest
// requests, not just a frontend-constant drift guard.

const pyGet = vi.fn();
const pyPost = vi.fn();
const pyDelete = vi.fn();
const pyPostBinary = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: {
    get: (...args: unknown[]) => pyGet(...args),
    post: (...args: unknown[]) => pyPost(...args),
    delete: (...args: unknown[]) => pyDelete(...args),
    postBinary: (...args: unknown[]) => pyPostBinary(...args),
  },
}));

vi.mock("../src/services/cache", () => ({
  getOrSet: vi.fn(async (_key: string, _ttl: number, loader: () => Promise<unknown>) => ({ value: await loader(), hit: false })),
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

function tokenFor(role: string, username = `test_${role}`) {
  return signAccessToken({ username, role, name: `Test ${role}` });
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("POST /quotation/rfq/draft — open to QUOTATION_ROLES (md/desk1/desk2)", () => {
  it("401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/quotation/rfq/draft").send({ rfq_text: "quote me 5 widgets" });
    expect(res.status).toBe(401);
  });

  it("403 for a role outside QUOTATION_ROLES (e.g. desk4)", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation/rfq/draft")
      .set("Authorization", `Bearer ${tokenFor("desk4")}`)
      .send({ rfq_text: "quote me 5 widgets" });
    expect(res.status).toBe(403);
    expect(pyPost).not.toHaveBeenCalled();
  });

  it("400 (validation) when rfq_text is missing", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/quotation/rfq/draft").set("Authorization", `Bearer ${tokenFor("desk1")}`).send({});
    expect(res.status).toBe(400);
    expect(pyPost).not.toHaveBeenCalled();
  });

  it("desk1 can create a draft, and the real server-side identity (never a client-supplied one) is forwarded", async () => {
    pyPost.mockResolvedValue({ draft_id: "abc123", status: "draft" });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation/rfq/draft")
      .set("Authorization", `Bearer ${tokenFor("desk1", "priyanshu")}`)
      .send({ rfq_text: "quote me 5 widgets", role: "md", created_by: "someone-else" }); // client-supplied values must be ignored
    expect(res.status).toBe(200);
    expect(pyPost).toHaveBeenCalledWith("/quotation/rfq/draft", { role: "desk1", rfq_text: "quote me 5 widgets", created_by: "priyanshu" });
  });

  it("desk2 can also create a draft", async () => {
    pyPost.mockResolvedValue({ draft_id: "abc123", status: "draft" });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation/rfq/draft")
      .set("Authorization", `Bearer ${tokenFor("desk2")}`)
      .send({ rfq_text: "quote me 5 widgets" });
    expect(res.status).toBe(200);
  });
});

describe("GET /quotation/rfq/drafts(/:id)", () => {
  it("lists drafts, forwarding the status filter", async () => {
    pyGet.mockResolvedValue({ drafts: [] });
    const app = await makeApp();
    const res = await request(app)
      .get("/api/quotation/rfq/drafts?status=draft")
      .set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyGet).toHaveBeenCalledWith("/quotation/rfq/drafts", { status: "draft" });
  });

  it("gets one draft by id", async () => {
    pyGet.mockResolvedValue({ draft_id: "abc123" });
    const app = await makeApp();
    const res = await request(app).get("/api/quotation/rfq/drafts/abc123").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(200);
    expect(pyGet).toHaveBeenCalledWith("/quotation/rfq/drafts/abc123");
  });
});

describe("POST /quotation/rfq/drafts/:id/approve — md-only", () => {
  it("403 for desk1 — approving is an md-only action, never granted by draft-creation authority", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation/rfq/drafts/abc123/approve")
      .set("Authorization", `Bearer ${tokenFor("desk1")}`)
      .send({ client: { name: "ABC Corp" } });
    expect(res.status).toBe(403);
    expect(pyPostBinary).not.toHaveBeenCalled();
  });

  it("md approving returns the real PDF bytes and headers, and forwards the real identity", async () => {
    pyPostBinary.mockResolvedValue({
      data: Buffer.from("fake pdf bytes"),
      headers: { "content-disposition": 'attachment; filename="Q.pdf"', "x-quote-no": "Q-170/11/2026" },
    });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation/rfq/drafts/abc123/approve")
      .set("Authorization", `Bearer ${tokenFor("md", "md_user")}`)
      .send({ client: { name: "ABC Corp" }, overrides: { "item 1": 150 } });
    expect(res.status).toBe(200);
    expect(res.headers["content-type"]).toBe("application/pdf");
    expect(res.headers["x-quote-no"]).toBe("Q-170/11/2026");
    expect(pyPostBinary).toHaveBeenCalledWith("/quotation/rfq/drafts/abc123/approve", {
      role: "md",
      decided_by: "md_user",
      client: { name: "ABC Corp" },
      overrides: { "item 1": 150 },
    });
  });

  it("a FastAPI 400 (e.g. missing price) is forwarded verbatim, not flattened to 500", async () => {
    pyPostBinary.mockRejectedValue({
      response: { status: 400, data: Buffer.from(JSON.stringify({ detail: "line 'X' still has no price" })) },
    });
    const app = await makeApp();
    const res = await request(app)
      .post("/api/quotation/rfq/drafts/abc123/approve")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ client: { name: "ABC Corp" } });
    expect(res.status).toBe(400);
    expect(res.body.detail).toBe("line 'X' still has no price");
  });
});

describe("POST /quotation/rfq/drafts/:id/reject — md-only", () => {
  it("403 for desk2", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/quotation/rfq/drafts/abc123/reject").set("Authorization", `Bearer ${tokenFor("desk2")}`);
    expect(res.status).toBe(403);
    expect(pyPost).not.toHaveBeenCalled();
  });

  it("md rejecting forwards the real identity", async () => {
    pyPost.mockResolvedValue({ status: "rejected", decided_by: "md_user" });
    const app = await makeApp();
    const res = await request(app).post("/api/quotation/rfq/drafts/abc123/reject").set("Authorization", `Bearer ${tokenFor("md", "md_user")}`);
    expect(res.status).toBe(200);
    expect(pyPost).toHaveBeenCalledWith("/quotation/rfq/drafts/abc123/reject", { role: "md", decided_by: "md_user" });
  });
});

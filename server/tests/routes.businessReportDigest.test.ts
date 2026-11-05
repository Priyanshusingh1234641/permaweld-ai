import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

const pyClientGet = vi.fn();
const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: (...args: unknown[]) => pyClientGet(...args), post: (...args: unknown[]) => pyClientPost(...args) },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/businessReportDigest.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/business-report-digest", routes);
  app.use(errorHandler);
  return app;
}

describe("Business Report Digest routes — md only (MASTER TASK v3, Part 6)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({ status: "OK", report: {}, subject: "s", body_text: "b" });
    pyClientPost.mockResolvedValue({ status: "OK", outbox_id: "abc", queued_at: "x" });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/business-report-digest/preview");
    expect(res.status).toBe(401);
  });

  it("returns 403 for a non-md role", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/business-report-digest/preview").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("md can preview the digest", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/business-report-digest/preview").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body.body_text).toBe("b");
    expect(pyClientGet).toHaveBeenCalledWith("/business-report-digest/preview", { role: "md" });
  });

  it("md can queue a test send", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/business-report-digest/queue-test-send").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body.outbox_id).toBe("abc");
    expect(pyClientPost).toHaveBeenCalledWith("/business-report-digest/queue-test-send?role=md", {});
  });

  it("desk1 cannot queue a test send", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/business-report-digest/queue-test-send").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientPost).not.toHaveBeenCalled();
  });
});

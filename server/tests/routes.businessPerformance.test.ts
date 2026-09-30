import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// Phase 60 — Business Performance Intelligence & Executive Decision
// Support. Mounts the REAL router with pyClient mocked — no real FastAPI
// call, no real business data touched, no real customer message sent.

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
  const { default: routes } = await import("../src/routes/businessPerformance.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/business-performance", routes);
  app.use(errorHandler);
  return app;
}

describe("Business Performance routes — md-only (Phase 60)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({});
    pyClientPost.mockResolvedValue({ status: "ok" });
    pyClientGetBinary.mockResolvedValue({ data: Buffer.from("%PDF-fake"), headers: { "content-disposition": 'attachment; filename="x.pdf"' } });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/business-performance/overview");
    expect(res.status).toBe(401);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 403 for a non-md role (e.g. desk3, even though desk3 can view Phase 59's collection intelligence)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/business-performance/overview").set("Authorization", `Bearer ${tokenFor("desk3")}`);
    expect(res.status).toBe(403);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("md can view the overview, with role forwarded from the real JWT", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/business-performance/overview").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientGet).toHaveBeenCalledWith("/business-performance/overview", { role: "md" });
  });

  it("md can view period comparison and driver analysis", async () => {
    const app = await makeApp();
    await request(app).get("/api/business-performance/period-comparison").set("Authorization", `Bearer ${tokenFor("md")}`);
    await request(app).get("/api/business-performance/driver-analysis").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(pyClientGet).toHaveBeenCalledWith("/business-performance/period-comparison", { role: "md" });
    expect(pyClientGet).toHaveBeenCalledWith("/business-performance/driver-analysis", { role: "md" });
  });

  it("desk1 is rejected from every endpoint including report generation", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/business-performance/report").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientGetBinary).not.toHaveBeenCalled();
  });

  it("md can generate the executive summary PDF and gets a real PDF content type", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/business-performance/report").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.headers["content-type"]).toBe("application/pdf");
    expect(pyClientGetBinary).toHaveBeenCalledWith("/business-performance/report", { role: "md" });
  });

  it("creating a task sends role/username from the real JWT, never the request body", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/business-performance/tasks")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ subject: "Acme Ltd", assigned_to: "md_user", due_date: "2026-10-05", role: "desk1", username: "attacker" });

    expect(pyClientPost).toHaveBeenCalledWith(
      "/business-performance/tasks",
      expect.objectContaining({ role: "md", username: "test_md", subject: "Acme Ltd" })
    );
  });

  it("rejects task creation with a blank subject at the schema level", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/business-performance/tasks")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ subject: "", assigned_to: "md", due_date: "2026-10-05" });
    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("rejects an invalid priority at the schema level", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/business-performance/tasks")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ subject: "Acme", assigned_to: "md", due_date: "2026-10-05", priority: "URGENT" });
    expect(res.status).toBe(400);
  });

  it("a real 404 (task not found / wrong domain) is forwarded correctly, not flattened to 500", async () => {
    pyClientPost.mockRejectedValue(
      Object.assign(new Error("Request failed with status code 404"), {
        response: { status: 404, data: { detail: "Unknown performance task: task_x" } },
      })
    );
    const app = await makeApp();
    const res = await request(app)
      .post("/api/business-performance/tasks/task_x")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ status: "COMPLETED" });
    expect(res.status).toBe(404);
    expect(res.body.error).toBe("Unknown performance task: task_x");
  });

  it("updating a task status only accepts the real task state values", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/business-performance/tasks/task_abc")
      .set("Authorization", `Bearer ${tokenFor("md")}`)
      .send({ status: "IN_PROGRESS" }); // not a real status
    expect(res.status).toBe(400);
  });

  it("md can list performance tasks", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/business-performance/tasks").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientGet).toHaveBeenCalledWith("/business-performance/tasks", { role: "md" });
  });
});

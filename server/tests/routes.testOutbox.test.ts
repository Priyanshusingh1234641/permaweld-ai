import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

const pyClientGet = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: (...args: unknown[]) => pyClientGet(...args), post: vi.fn() },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/testOutbox.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/test-outbox", routes);
  app.use(errorHandler);
  return app;
}

describe("TEST MODE outbox routes — md only (MASTER TASK v3, Parts 4/6/8)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({ status: "OK", records: [] });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/test-outbox/list");
    expect(res.status).toBe(401);
  });

  it("returns 403 for a non-md role", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/test-outbox/list").set("Authorization", `Bearer ${tokenFor("desk4")}`);
    expect(res.status).toBe(403);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("md can list the outbox with no filters", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/test-outbox/list").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(pyClientGet).toHaveBeenCalledWith("/test-outbox/list", { role: "md" });
  });

  it("passes channel and limit query params through", async () => {
    const app = await makeApp();
    await request(app).get("/api/test-outbox/list?channel=email&limit=10").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(pyClientGet).toHaveBeenCalledWith("/test-outbox/list", { role: "md", channel: "email", limit: "10" });
  });
});

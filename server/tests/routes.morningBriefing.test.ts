import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// MASTER TASK v3, Part 6 — MD Morning Briefing.
// Mounts the REAL router with pyClient mocked — no real FastAPI call.

const pyClientGet = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: (...args: unknown[]) => pyClientGet(...args), post: vi.fn() },
}));

function tokenFor(role: string) {
  return signAccessToken({ username: `test_${role}`, role, name: `Test ${role}` });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/morningBriefing.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/morning-briefing", routes);
  app.use(errorHandler);
  return app;
}

describe("Morning Briefing routes — md only (MASTER TASK v3, Part 6)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientGet.mockResolvedValue({ status: "OK", date: "2026-10-09", spoken_text: "Good morning.", sections: {}, generated_at: "x" });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/morning-briefing/today");
    expect(res.status).toBe(401);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("returns 403 for a non-md role (e.g. desk1)", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/morning-briefing/today").set("Authorization", `Bearer ${tokenFor("desk1")}`);
    expect(res.status).toBe(403);
    expect(pyClientGet).not.toHaveBeenCalled();
  });

  it("md can fetch today's briefing", async () => {
    const app = await makeApp();
    const res = await request(app).get("/api/morning-briefing/today").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(200);
    expect(res.body.spoken_text).toBe("Good morning.");
    expect(pyClientGet).toHaveBeenCalledWith("/morning-briefing/today", { role: "md" });
  });

  it("a real error from FastAPI is forwarded, not flattened to 500", async () => {
    pyClientGet.mockRejectedValue(
      Object.assign(new Error("Request failed with status code 403"), {
        response: { status: 403, data: { detail: "role 'desk1' is not authorized" } },
      })
    );
    const app = await makeApp();
    const res = await request(app).get("/api/morning-briefing/today").set("Authorization", `Bearer ${tokenFor("md")}`);
    expect(res.status).toBe(403);
    expect(res.body.detail).toBe("role 'desk1' is not authorized");
  });
});

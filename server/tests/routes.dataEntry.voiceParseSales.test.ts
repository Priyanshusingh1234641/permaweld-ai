import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// MASTER TASK v3, Part 7 — "voice entry with tap-to-save." This proxy
// route has no write path anywhere - it only forwards a transcript and
// returns whatever draft FastAPI computed.

const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: (...args: unknown[]) => pyClientPost(...args), get: vi.fn() },
}));

function tokenFor(username: string, role = "desk1") {
  return signAccessToken({ username, role, name: "Test User" });
}

async function makeApp() {
  const { default: routes } = await import("../src/routes/dataEntry.routes");
  const { errorHandler } = await import("../src/middleware/errorHandler");
  const app = express();
  app.use(express.json());
  app.use("/api/data-entry", routes);
  app.use(errorHandler);
  return app;
}

describe("POST /data-entry/voice-parse/sales (MASTER TASK v3, Part 7)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientPost.mockResolvedValue({ status: "OK", draft: { client_name: "Acme" }, transcript: "acme" });
  });

  it("returns 401 with no token", async () => {
    const app = await makeApp();
    const res = await request(app).post("/api/data-entry/voice-parse/sales").send({ transcript: "acme" });
    expect(res.status).toBe(401);
    expect(pyClientPost).not.toHaveBeenCalled();
  });

  it("forwards a real transcript and returns the real draft", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/data-entry/voice-parse/sales")
      .set("Authorization", `Bearer ${tokenFor("desk1.user")}`)
      .send({ transcript: "add sales entry for acme" });

    expect(res.status).toBe(200);
    expect(res.body.draft.client_name).toBe("Acme");
    expect(pyClientPost).toHaveBeenCalledWith("/data-entry/voice-parse/sales", { transcript: "add sales entry for acme" });
  });

  it("rejects an empty transcript before ever calling FastAPI", async () => {
    const app = await makeApp();
    const res = await request(app)
      .post("/api/data-entry/voice-parse/sales")
      .set("Authorization", `Bearer ${tokenFor("desk1.user")}`)
      .send({ transcript: "" });

    expect(res.status).toBe(400);
    expect(pyClientPost).not.toHaveBeenCalled();
  });
});

import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";
import { signAccessToken } from "../src/auth/jwt";

// MASTER TASK v3, Part 7 — audit trail. Every manual Data Entry POST
// route must forward the REAL authenticated username to FastAPI (never
// trust a client-supplied one — validate() strips unknown body fields
// via zod's default .parse() behavior, so a spoofed "username" in the
// request body can never reach pyClient either way).

const pyClientPost = vi.fn();

vi.mock("../src/services/pyClient", () => ({
  pyClient: { post: (...args: unknown[]) => pyClientPost(...args), get: vi.fn() },
}));

function tokenFor(username: string, role = "md") {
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

describe("Data Entry routes — audit trail (MASTER TASK v3, Part 7)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pyClientPost.mockResolvedValue({ status: "ok" });
  });

  it("POST /sales forwards the real authenticated username, never a client-supplied one", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/data-entry/sales")
      .set("Authorization", `Bearer ${tokenFor("desk1.real")}`)
      .send({ date: "2026-10-09", client_name: "Acme Co", quantity: 2, rate: 500, username: "attacker" });

    expect(pyClientPost).toHaveBeenCalledWith("/data-entry/sales", expect.objectContaining({ username: "desk1.real" }));
  });

  it("POST /billing forwards the real authenticated username", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/data-entry/billing")
      .set("Authorization", `Bearer ${tokenFor("desk3.real")}`)
      .send({ date: "2026-10-09", job_from: "2026-10-01", job_to: "2026-10-05", client_name: "Acme Co", invoice_no: "INV-1", amount: 1000 });

    expect(pyClientPost).toHaveBeenCalledWith("/data-entry/billing", expect.objectContaining({ username: "desk3.real" }));
  });

  it("POST /tender forwards the real authenticated username", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/data-entry/tender")
      .set("Authorization", `Bearer ${tokenFor("desk2.real")}`)
      .send({ date: "2026-10-09", client_name: "Acme Co", tender_value: 5000 });

    expect(pyClientPost).toHaveBeenCalledWith("/data-entry/tender", expect.objectContaining({ username: "desk2.real" }));
  });

  it("POST /stock-in forwards the real authenticated username", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/data-entry/stock-in")
      .set("Authorization", `Bearer ${tokenFor("desk4.real")}`)
      .send({ date: "2026-10-09", product: "Omega 77", qty_received: 10 });

    expect(pyClientPost).toHaveBeenCalledWith("/data-entry/stock-in", expect.objectContaining({ username: "desk4.real" }));
  });

  it("POST /stock-dispatch forwards the real authenticated username", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/data-entry/stock-dispatch")
      .set("Authorization", `Bearer ${tokenFor("desk4.real")}`)
      .send({ date: "2026-10-09", product: "Omega 77", client_name: "Acme Co", qty_dispatched: 5 });

    expect(pyClientPost).toHaveBeenCalledWith("/data-entry/stock-dispatch", expect.objectContaining({ username: "desk4.real" }));
  });

  it("POST /tender-submission forwards the real authenticated username", async () => {
    const app = await makeApp();
    await request(app)
      .post("/api/data-entry/tender-submission")
      .set("Authorization", `Bearer ${tokenFor("desk2.real")}`)
      .send({ submission_date: "2026-10-09", client_name: "Acme Co", deadline: "2026-10-20" });

    expect(pyClientPost).toHaveBeenCalledWith("/data-entry/tender-submission", expect.objectContaining({ username: "desk2.real" }));
  });
});

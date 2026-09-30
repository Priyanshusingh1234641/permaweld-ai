import { describe, expect, it, vi } from "vitest";
import { z } from "zod";
import type { Request, Response } from "express";
import { validate } from "../src/middleware/validate";

// Phase 13, Track C — Priority A test #3. Pure middleware, synthetic req/res.

function mockRes() {
  const res: Partial<Response> = {};
  res.status = vi.fn().mockReturnValue(res);
  res.json = vi.fn().mockReturnValue(res);
  return res as Response;
}

const schema = z.object({ to_emails: z.array(z.string().email()).min(1) });

describe("validate", () => {
  it("returns 400 with issues when the body fails schema validation", () => {
    const req = { body: { to_emails: ["not-an-email"] } } as Request;
    const res = mockRes();
    const next = vi.fn();
    validate(schema)(req, res, next);
    expect(res.status).toHaveBeenCalledWith(400);
    const payload = (res.json as any).mock.calls[0][0];
    expect(payload.error).toBe("Validation failed");
    expect(payload.issues.length).toBeGreaterThan(0);
    expect(next).not.toHaveBeenCalled();
  });

  it("returns 400 when a required field is missing", () => {
    const req = { body: {} } as Request;
    const res = mockRes();
    const next = vi.fn();
    validate(schema)(req, res, next);
    expect(res.status).toHaveBeenCalledWith(400);
    expect(next).not.toHaveBeenCalled();
  });

  it("attaches the parsed data and calls next() on valid input", () => {
    const req = { body: { to_emails: ["md@example.com"] } } as Request;
    const res = mockRes();
    const next = vi.fn();
    validate(schema)(req, res, next);
    expect(next).toHaveBeenCalledOnce();
    expect(req.body).toEqual({ to_emails: ["md@example.com"] });
    expect(res.status).not.toHaveBeenCalled();
  });

  it("validates against query/params when a different source is specified", () => {
    const querySchema = z.object({ category: z.string().optional() });
    const req = { query: { category: "OMEGA" } } as unknown as Request;
    const res = mockRes();
    const next = vi.fn();
    validate(querySchema, "query")(req, res, next);
    expect(next).toHaveBeenCalledOnce();
    expect(req.query).toEqual({ category: "OMEGA" });
  });
});

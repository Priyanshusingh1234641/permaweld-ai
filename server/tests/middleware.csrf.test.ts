import { describe, expect, it, vi } from "vitest";
import { generateCsrfToken, requireCsrf } from "../src/middleware/csrf";

function mockReqRes(cookies: Record<string, string>, headers: Record<string, string>) {
  const req: any = { cookies, headers };
  const res: any = { status: vi.fn().mockReturnThis(), json: vi.fn() };
  const next = vi.fn();
  return { req, res, next };
}

describe("generateCsrfToken", () => {
  it("produces a long random hex string, different every call", () => {
    const a = generateCsrfToken();
    const b = generateCsrfToken();
    expect(a).toMatch(/^[0-9a-f]{64}$/);
    expect(a).not.toBe(b);
  });
});

describe("requireCsrf", () => {
  it("calls next() when the cookie and header match", () => {
    const { req, res, next } = mockReqRes({ csrf_token: "abc123" }, { "x-csrf-token": "abc123" });
    requireCsrf(req, res, next);
    expect(next).toHaveBeenCalled();
    expect(res.status).not.toHaveBeenCalled();
  });

  it("rejects with 403 when the header is missing", () => {
    const { req, res, next } = mockReqRes({ csrf_token: "abc123" }, {});
    requireCsrf(req, res, next);
    expect(next).not.toHaveBeenCalled();
    expect(res.status).toHaveBeenCalledWith(403);
  });

  it("rejects with 403 when the cookie is missing", () => {
    const { req, res, next } = mockReqRes({}, { "x-csrf-token": "abc123" });
    requireCsrf(req, res, next);
    expect(next).not.toHaveBeenCalled();
    expect(res.status).toHaveBeenCalledWith(403);
  });

  it("rejects with 403 when the cookie and header don't match (forged header)", () => {
    const { req, res, next } = mockReqRes({ csrf_token: "real-token" }, { "x-csrf-token": "forged-token" });
    requireCsrf(req, res, next);
    expect(next).not.toHaveBeenCalled();
    expect(res.status).toHaveBeenCalledWith(403);
  });
});

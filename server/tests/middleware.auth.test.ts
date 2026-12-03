import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Request, Response } from "express";
import { clearUserStatusCache, requireAuth, requireMd, requireOwnRoleOrMd, requireRole } from "../src/middleware/auth";
import { signAccessToken } from "../src/auth/jwt";

// Phase 13, Track C — Priority A test #1/#2. Pure middleware functions,
// tested directly with synthetic req/res objects — no Express app, no
// server, no real HTTP. requireAuth uses the REAL signAccessToken/
// verifyAccessToken round trip against the real JWT_SECRET (loaded from
// the real .env via config/env.ts), not a mock, so this exercises the
// actual authorization boundary, not a stand-in for it.
//
// RBAC audit fix (2026-11-19, Fix 3) — auth/users.ts IS mocked below
// (only getUser is ever called by requireAuth's new revocation check),
// but ONLY for tokens that carry a tokenVersion claim at all — every
// pre-existing test above signs a bare {username,role,name} token (the
// legacy shape) and never reaches getUser, so none of them needed any
// change.

const getUser = vi.fn();
vi.mock("../src/auth/users", () => ({
  getUser: (...a: unknown[]) => getUser(...a),
}));

function mockRes() {
  const res: Partial<Response> = {};
  res.status = vi.fn().mockReturnValue(res);
  res.json = vi.fn().mockReturnValue(res);
  return res as Response;
}

describe("requireAuth", () => {
  it("returns 401 when no Authorization header is present", () => {
    const req = { headers: {} } as Request;
    const res = mockRes();
    const next = vi.fn();
    requireAuth(req, res, next);
    expect(res.status).toHaveBeenCalledWith(401);
    expect(res.json).toHaveBeenCalledWith({ error: "Missing bearer token" });
    expect(next).not.toHaveBeenCalled();
  });

  it("returns 401 when the header is not a Bearer token", () => {
    const req = { headers: { authorization: "Basic abc123" } } as Request;
    const res = mockRes();
    const next = vi.fn();
    requireAuth(req, res, next);
    expect(res.status).toHaveBeenCalledWith(401);
    expect(next).not.toHaveBeenCalled();
  });

  it("returns 401 for an invalid/malformed token", () => {
    const req = { headers: { authorization: "Bearer not-a-real-jwt" } } as Request;
    const res = mockRes();
    const next = vi.fn();
    requireAuth(req, res, next);
    expect(res.status).toHaveBeenCalledWith(401);
    expect(res.json).toHaveBeenCalledWith({ error: "Invalid or expired token" });
    expect(next).not.toHaveBeenCalled();
  });

  it("sets req.user and calls next() for a real, validly-signed token", () => {
    const token = signAccessToken({ username: "test_md", role: "md", name: "Test MD" });
    const req = { headers: { authorization: `Bearer ${token}` } } as Request;
    const res = mockRes();
    const next = vi.fn();
    requireAuth(req, res, next);
    expect(next).toHaveBeenCalledOnce();
    expect(req.user).toMatchObject({ username: "test_md", role: "md", name: "Test MD" });
    expect(res.status).not.toHaveBeenCalled();
  });
});

// RBAC audit fix (2026-11-19, Fix 3) — requireAuth must reject a
// token whose user has since been deleted, disabled, or whose
// tokenVersion no longer matches (a password reset) — checked on every
// request, not just at /refresh. Only exercised by tokens that carry a
// tokenVersion claim (every real token minted since Fix 3); the bare
// {username,role,name} tokens used throughout this file and the rest of
// the test suite are untouched (see the file-level comment above).
describe("requireAuth — per-request revocation check (Fix 3)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    clearUserStatusCache();
  });

  afterEach(() => {
    clearUserStatusCache();
  });

  function tokenWithVersion(username: string, role: string, tokenVersion: number) {
    return signAccessToken({ username, role, name: "Test", tokenVersion });
  }

  it("calls next() when the user exists, is active, and tokenVersion matches", () => {
    getUser.mockReturnValue({ role: "desk4", name: "Test", tokenVersion: 2 });
    const token = tokenWithVersion("desk4", "desk4", 2);
    const req = { headers: { authorization: `Bearer ${token}` } } as Request;
    const res = mockRes();
    const next = vi.fn();

    requireAuth(req, res, next);

    expect(next).toHaveBeenCalledOnce();
    expect(res.status).not.toHaveBeenCalled();
  });

  it("rejects a token whose user no longer exists (deleted)", () => {
    getUser.mockReturnValue(undefined);
    const token = tokenWithVersion("deleted_user", "desk4", 0);
    const req = { headers: { authorization: `Bearer ${token}` } } as Request;
    const res = mockRes();
    const next = vi.fn();

    requireAuth(req, res, next);

    expect(res.status).toHaveBeenCalledWith(401);
    expect(res.json).toHaveBeenCalledWith({ error: "Session invalidated — please log in again" });
    expect(next).not.toHaveBeenCalled();
  });

  it("rejects a token for a user who has since been disabled", () => {
    getUser.mockReturnValue({ role: "desk4", name: "Test", tokenVersion: 0, active: false });
    const token = tokenWithVersion("desk4", "desk4", 0);
    const req = { headers: { authorization: `Bearer ${token}` } } as Request;
    const res = mockRes();
    const next = vi.fn();

    requireAuth(req, res, next);

    expect(res.status).toHaveBeenCalledWith(401);
    expect(next).not.toHaveBeenCalled();
  });

  it("rejects a token whose tokenVersion no longer matches (a password reset happened since)", () => {
    getUser.mockReturnValue({ role: "desk4", name: "Test", tokenVersion: 3 }); // bumped since the token was minted
    const token = tokenWithVersion("desk4", "desk4", 2);
    const req = { headers: { authorization: `Bearer ${token}` } } as Request;
    const res = mockRes();
    const next = vi.fn();

    requireAuth(req, res, next);

    expect(res.status).toHaveBeenCalledWith(401);
    expect(next).not.toHaveBeenCalled();
  });

  it("skips the revocation check entirely for a legacy token with no tokenVersion claim, never calling getUser", () => {
    const token = signAccessToken({ username: "desk4", role: "desk4", name: "Test" }); // no tokenVersion
    const req = { headers: { authorization: `Bearer ${token}` } } as Request;
    const res = mockRes();
    const next = vi.fn();

    requireAuth(req, res, next);

    expect(next).toHaveBeenCalledOnce();
    expect(getUser).not.toHaveBeenCalled();
  });

  it("caches the user's status briefly — a second request within the TTL does not call getUser again", () => {
    getUser.mockReturnValue({ role: "desk4", name: "Test", tokenVersion: 1 });
    const token = tokenWithVersion("desk4", "desk4", 1);

    requireAuth({ headers: { authorization: `Bearer ${token}` } } as Request, mockRes(), vi.fn());
    requireAuth({ headers: { authorization: `Bearer ${token}` } } as Request, mockRes(), vi.fn());

    expect(getUser).toHaveBeenCalledTimes(1);
  });

  it("a disable that happens AFTER the cache was populated still takes effect once the cache is cleared", () => {
    getUser.mockReturnValueOnce({ role: "desk4", name: "Test", tokenVersion: 1 }).mockReturnValueOnce({ role: "desk4", name: "Test", tokenVersion: 1, active: false });
    const token = tokenWithVersion("desk4", "desk4", 1);

    const next1 = vi.fn();
    requireAuth({ headers: { authorization: `Bearer ${token}` } } as Request, mockRes(), next1);
    expect(next1).toHaveBeenCalledOnce();

    clearUserStatusCache(); // simulates the TTL having elapsed
    const res2 = mockRes();
    const next2 = vi.fn();
    requireAuth({ headers: { authorization: `Bearer ${token}` } } as Request, res2, next2);

    expect(next2).not.toHaveBeenCalled();
    expect(res2.status).toHaveBeenCalledWith(401);
  });
});

describe("requireRole", () => {
  // Urgent fix, 2026-12-03: the message used to be one flat string
  // ("Not permitted for your desk") regardless of what the blocked
  // request was doing. A desk blocked from SAVING an invoice (POST) must
  // never be told they can't "view" it — the message is now built from
  // the HTTP method.
  it("returns 403 when req.user is missing entirely, with a method-aware message", () => {
    const req = { method: "GET" } as Request;
    const res = mockRes();
    const next = vi.fn();
    requireRole("md")(req, res, next);
    expect(res.status).toHaveBeenCalledWith(403);
    expect(res.json).toHaveBeenCalledWith({ error: "Your role does not have permission to view this." });
    expect(next).not.toHaveBeenCalled();
  });

  it.each([
    ["GET", "view"],
    ["POST", "create"],
    ["PUT", "edit"],
    ["PATCH", "edit"],
    ["DELETE", "delete"],
  ] as const)("a blocked %s request says '%s', never 'view' for a non-GET", (method, verb) => {
    const req = { method, user: { username: "u", role: "desk4", name: "U" } } as Request;
    const res = mockRes();
    requireRole("md")(req, res, vi.fn());
    expect(res.json).toHaveBeenCalledWith({ error: `Your role does not have permission to ${verb} this.` });
  });

  it("returns 403 when the user's role is not in the allowed list", () => {
    const req = { user: { username: "u", role: "desk1", name: "U" } } as Request;
    const res = mockRes();
    const next = vi.fn();
    requireRole("md", "desk4")(req, res, next);
    expect(res.status).toHaveBeenCalledWith(403);
    expect(next).not.toHaveBeenCalled();
  });

  it("calls next() when the user's role is in the allowed list", () => {
    const req = { user: { username: "u", role: "desk4", name: "U" } } as Request;
    const res = mockRes();
    const next = vi.fn();
    requireRole("md", "desk4")(req, res, next);
    expect(next).toHaveBeenCalledOnce();
    expect(res.status).not.toHaveBeenCalled();
  });

  it("allows md through any role list it appears in, and rejects roles not listed", () => {
    const mdReq = { user: { username: "u", role: "md", name: "U" } } as Request;
    const res1 = mockRes();
    const next1 = vi.fn();
    requireRole("md")(mdReq, res1, next1);
    expect(next1).toHaveBeenCalledOnce();

    const desk3Req = { user: { username: "u", role: "desk3", name: "U" } } as Request;
    const res2 = mockRes();
    const next2 = vi.fn();
    requireRole("md")(desk3Req, res2, next2);
    expect(res2.status).toHaveBeenCalledWith(403);
  });
});

describe("requireMd", () => {
  // Phase 14, Part 4 — the shared implementation consolidated from 4
  // identical duplicate copies previously in admin.routes.ts,
  // backup.routes.ts, scheduler.routes.ts, and settings.routes.ts. This
  // test locks in the exact pre-existing message/status so the
  // consolidation can never silently change any of those 4 routes' behavior.
  it("returns 403 with the exact original message for a non-md role", () => {
    const req = { user: { username: "u", role: "desk1", name: "U" } } as Request;
    const res = mockRes();
    const next = vi.fn();
    requireMd(req, res, next);
    expect(res.status).toHaveBeenCalledWith(403);
    expect(res.json).toHaveBeenCalledWith({ error: "Only MD can perform this action" });
    expect(next).not.toHaveBeenCalled();
  });

  it("returns 403 when req.user is missing entirely", () => {
    const req = {} as Request;
    const res = mockRes();
    const next = vi.fn();
    requireMd(req, res, next);
    expect(res.status).toHaveBeenCalledWith(403);
    expect(next).not.toHaveBeenCalled();
  });

  it("calls next() for the md role", () => {
    const req = { user: { username: "u", role: "md", name: "U" } } as Request;
    const res = mockRes();
    const next = vi.fn();
    requireMd(req, res, next);
    expect(next).toHaveBeenCalledOnce();
    expect(res.status).not.toHaveBeenCalled();
  });
});

describe("requireOwnRoleOrMd", () => {
  // Phase 63 — closes a real cross-account access bug: gmail.routes.ts
  // previously relied on requireRole alone, which only confirms the
  // caller has SOME valid desk role, never that the URL's :role actually
  // belongs to them. Any desk1/2/3/md user could read/send as any OTHER
  // role's connected Gmail account just by changing the path param.
  it("calls next() when the URL's :role matches the caller's own role", () => {
    const req = { user: { username: "u", role: "desk1", name: "U" }, params: { role: "desk1" } } as unknown as Request;
    const res = mockRes();
    const next = vi.fn();
    requireOwnRoleOrMd("role")(req, res, next);
    expect(next).toHaveBeenCalledOnce();
    expect(res.status).not.toHaveBeenCalled();
  });

  it("returns 403 when a non-md user requests a DIFFERENT role's resource", () => {
    const req = { user: { username: "u", role: "desk1", name: "U" }, params: { role: "md" } } as unknown as Request;
    const res = mockRes();
    const next = vi.fn();
    requireOwnRoleOrMd("role")(req, res, next);
    expect(res.status).toHaveBeenCalledWith(403);
    expect(res.json).toHaveBeenCalledWith({ error: "You can only access your own account" });
    expect(next).not.toHaveBeenCalled();
  });

  it("allows md through for ANY :role (md can view all desks' inboxes by design)", () => {
    for (const target of ["md", "desk1", "desk2", "desk3"]) {
      const req = { user: { username: "u", role: "md", name: "U" }, params: { role: target } } as unknown as Request;
      const res = mockRes();
      const next = vi.fn();
      requireOwnRoleOrMd("role")(req, res, next);
      expect(next).toHaveBeenCalledOnce();
      expect(res.status).not.toHaveBeenCalled();
    }
  });

  it("returns 403 when req.user is missing entirely", () => {
    const req = { params: { role: "md" } } as unknown as Request;
    const res = mockRes();
    const next = vi.fn();
    requireOwnRoleOrMd("role")(req, res, next);
    expect(res.status).toHaveBeenCalledWith(403);
    expect(next).not.toHaveBeenCalled();
  });

  it("supports a custom param name", () => {
    const req = { user: { username: "u", role: "desk3", name: "U" }, params: { ownerRole: "desk3" } } as unknown as Request;
    const res = mockRes();
    const next = vi.fn();
    requireOwnRoleOrMd("ownerRole")(req, res, next);
    expect(next).toHaveBeenCalledOnce();
  });
});

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import request from "supertest";
import bcrypt from "bcrypt";
import { signRefreshToken, signResetToken, verifyAccessToken, verifyRefreshToken } from "../src/auth/jwt";

// Bug-fix verification: a password reset (self-service or admin-
// triggered) must invalidate the target user's existing sessions — this
// app is otherwise fully stateless JWTs with no server-side session
// store, so the only real mechanism is a per-user tokenVersion embedded
// in the refresh token and checked on every /refresh (see auth/users.ts's
// resetUserPassword() and routes/auth.routes.ts's /refresh).
//
// Fresh app import per test (vi.resetModules()) so /api/auth/login's own
// 5-requests-per-15-min rate limiter never carries state between tests.

const getUser = vi.fn();
const resetUserPassword = vi.fn();
const recordLogin = vi.fn();

vi.mock("../src/auth/users", () => ({
  getUser: (...a: unknown[]) => getUser(...a),
  resetUserPassword: (...a: unknown[]) => resetUserPassword(...a),
}));

vi.mock("../src/auth/loginHistory", () => ({
  recordLogin: (...a: unknown[]) => recordLogin(...a),
  getHistory: vi.fn(() => []),
  clearHistory: vi.fn(),
}));

function bcryptHashFor(password: string) {
  // Real bcrypt hash, not a stub — /login calls the real bcrypt.compareSync.
  return bcrypt.hashSync(password, 4); // low cost factor — fast in tests, still real bcrypt
}

function extractRefreshToken(res: request.Response): string {
  const raw = res.headers["set-cookie"];
  const cookies: string[] = Array.isArray(raw) ? raw : raw ? [raw] : [];
  const cookie = cookies.find((c: string) => c.startsWith("refresh_token="));
  if (!cookie) throw new Error("refresh_token cookie not set");
  return cookie.split(";")[0].split("=")[1];
}

describe("auth routes — session invalidation via tokenVersion", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  // The rate-limited /api/auth/login path is measurably slower to exercise
  // cold than every other route in this suite (confirmed: correct, just
  // slow, not hung) — a longer per-test timeout, not a skip.
  it(
    "login issues a refresh token carrying the user's CURRENT tokenVersion",
    async () => {
      getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk4", name: "Desk Four", desk: "Stock", hashAlg: "bcrypt", tokenVersion: 5 });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk4", password: "correctpw" });

      expect(res.status).toBe(200);
      const refreshToken = extractRefreshToken(res);
      expect(verifyRefreshToken(refreshToken).tokenVersion).toBe(5);
      // RBAC audit fix (2026-11-19, Fix 3) — the access token now carries
      // the same tokenVersion, so requireAuth can check it on every
      // request, not just at /refresh.
      expect(verifyAccessToken(res.body.accessToken).tokenVersion).toBe(5);
    },
    15000
  );

  it(
    "login defaults to tokenVersion 0 for a pre-existing user record with no tokenVersion field",
    async () => {
      getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk4", name: "Desk Four", desk: "Stock", hashAlg: "bcrypt" });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk4", password: "correctpw" });

      expect(verifyRefreshToken(extractRefreshToken(res)).tokenVersion).toBe(0);
    },
    15000
  );

  it("refresh succeeds when the token's tokenVersion matches the user's current one", async () => {
    getUser.mockReturnValue({ role: "desk4", name: "Desk Four", tokenVersion: 2 });
    const { default: app } = await import("../src/app");
    const token = signRefreshToken("desk4", 2);

    const res = await request(app).post("/api/auth/refresh").set("Cookie", `refresh_token=${token}`);

    expect(res.status).toBe(200);
    expect(res.body.accessToken).toBeTruthy();
    // RBAC audit fix (2026-11-19, Fix 3) — the freshly-minted access
    // token must carry the user's CURRENT tokenVersion too, not just the
    // refresh token, so requireAuth's own per-request check stays correct.
    expect(verifyAccessToken(res.body.accessToken).tokenVersion).toBe(2);
  });

  it("refresh is REJECTED once the user's tokenVersion has moved past the token's own — the real session-invalidation check", async () => {
    // Simulates: desk4 logged in (refresh token minted at tokenVersion 2),
    // an MD then reset desk4's password (bumping it to 3 server-side),
    // and desk4's browser still holds the OLD refresh token.
    getUser.mockReturnValue({ role: "desk4", name: "Desk Four", tokenVersion: 3 });
    const { default: app } = await import("../src/app");
    const staleToken = signRefreshToken("desk4", 2);

    const res = await request(app).post("/api/auth/refresh").set("Cookie", `refresh_token=${staleToken}`);

    expect(res.status).toBe(401);
    expect(res.body).toEqual({ error: "Session invalidated — please log in again" });
  });

  it("self-service reset-password bumps the session's own tokenVersion to match the new, post-reset value", async () => {
    getUser.mockReturnValue({ role: "desk4", name: "Desk Four", desk: "Stock" });
    resetUserPassword.mockReturnValue({ role: "desk4", name: "Desk Four", desk: "Stock", tokenVersion: 1 });
    const { default: app } = await import("../src/app");
    const resetToken = signResetToken("desk4");

    const res = await request(app).post("/api/auth/reset-password").send({ resetToken, newPassword: "brandnewpw123" });

    expect(res.status).toBe(200);
    expect(resetUserPassword).toHaveBeenCalledWith("desk4", expect.any(String));
    expect(verifyRefreshToken(extractRefreshToken(res)).tokenVersion).toBe(1);
  });

  it("refresh with no cookie at all is a clean 401, not a crash", async () => {
    const { default: app } = await import("../src/app");
    const res = await request(app).post("/api/auth/refresh");
    expect(res.status).toBe(401);
    expect(res.body).toEqual({ error: "Missing refresh token" });
  });
});

// RBAC audit fix (2026-11-19, Fix 2) — a disabled user (UserRecord.active
// === false) must not be able to log in, finish a legacy forced reset, or
// refresh an existing session into a new access token.
describe("auth routes — disabled accounts (Fix 2, 2026-11-19)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it(
    "login rejects a disabled user even with the CORRECT password, and records it as a failed attempt",
    async () => {
      getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk4", name: "Desk Four", desk: "Stock", hashAlg: "bcrypt", active: false });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk4", password: "correctpw" });

      expect(res.status).toBe(401);
      expect(res.body).toEqual({ error: "This account has been disabled. Contact an administrator." });
      expect(recordLogin).toHaveBeenCalledWith("desk4", "desk4", "Desk Four", "failed");
    },
    15000
  );

  it(
    "login with a WRONG password on a disabled account still returns the generic invalid-credentials message, never revealing the account is disabled",
    async () => {
      getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk4", name: "Desk Four", desk: "Stock", hashAlg: "bcrypt", active: false });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk4", password: "wrongpw" });

      expect(res.status).toBe(401);
      expect(res.body).toEqual({ error: "Invalid username or password" });
    },
    15000
  );

  it(
    "login succeeds for the same user once active is true (or absent)",
    async () => {
      getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk4", name: "Desk Four", desk: "Stock", hashAlg: "bcrypt" });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk4", password: "correctpw" });

      expect(res.status).toBe(200);
    },
    15000
  );

  it("reset-password rejects a disabled account, never calling resetUserPassword", async () => {
    getUser.mockReturnValue({ role: "desk4", name: "Desk Four", desk: "Stock", active: false });
    const { default: app } = await import("../src/app");
    const resetToken = signResetToken("desk4");

    const res = await request(app).post("/api/auth/reset-password").send({ resetToken, newPassword: "brandnewpw123" });

    expect(res.status).toBe(401);
    expect(res.body).toEqual({ error: "This account has been disabled. Contact an administrator." });
    expect(resetUserPassword).not.toHaveBeenCalled();
  });

  it("refresh rejects a disabled account even with a tokenVersion-matching refresh token", async () => {
    getUser.mockReturnValue({ role: "desk4", name: "Desk Four", tokenVersion: 2, active: false });
    const { default: app } = await import("../src/app");
    const token = signRefreshToken("desk4", 2);

    const res = await request(app).post("/api/auth/refresh").set("Cookie", `refresh_token=${token}`);

    expect(res.status).toBe(401);
    expect(res.body).toEqual({ error: "This account has been disabled. Contact an administrator." });
  });
});

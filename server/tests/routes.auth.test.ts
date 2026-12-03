import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import request from "supertest";
import bcrypt from "bcrypt";
import { signAccessToken, signRefreshToken, signResetToken, verifyAccessToken, verifyRefreshToken } from "../src/auth/jwt";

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
const updateUser = vi.fn();
const recordLogin = vi.fn();

vi.mock("../src/auth/users", () => ({
  getUser: (...a: unknown[]) => getUser(...a),
  resetUserPassword: (...a: unknown[]) => resetUserPassword(...a),
  updateUser: (...a: unknown[]) => updateUser(...a),
}));

vi.mock("../src/auth/loginHistory", () => ({
  recordLogin: (...a: unknown[]) => recordLogin(...a),
  getHistory: vi.fn(() => []),
  clearHistory: vi.fn(),
}));

// Email-code login verification (LOGIN_EMAIL_CODE_MODE) — mocked at the
// same module boundary as users/loginHistory above, so /login's own
// branching is exercised against real request/response behavior while
// the code/email/device internals stay isolated (each has its own
// dedicated unit tests: auth.otp.test.ts, auth.loginSecurity.test.ts).
const issueCode = vi.fn();
const verifyAttempt = vi.fn();
const canResend = vi.fn();
const resendCodeFn = vi.fn();
const generateCode = vi.fn(() => "654321");
const clearCode = vi.fn();

vi.mock("../src/auth/otp", () => ({
  issueCode: (...a: unknown[]) => issueCode(...a),
  verifyAttempt: (...a: unknown[]) => verifyAttempt(...a),
  canResend: (...a: unknown[]) => canResend(...a),
  resendCode: (...a: unknown[]) => resendCodeFn(...a),
  generateCode: (...a: unknown[]) => generateCode(...a),
  clearCode: (...a: unknown[]) => clearCode(...a),
}));

const generateRecoveryCodes = vi.fn();
const consumeRecoveryCode = vi.fn();

vi.mock("../src/auth/recoveryCodes", () => ({
  generateRecoveryCodes: (...a: unknown[]) => generateRecoveryCodes(...a),
  consumeRecoveryCode: (...a: unknown[]) => consumeRecoveryCode(...a),
  looksLikeRecoveryCode: (code: string) => /^[0-9a-f]{10}$/i.test(code.trim()),
}));

const sendLoginCode = vi.fn();
const alertMd = vi.fn();

vi.mock("../src/services/notify", () => ({
  sendLoginCode: (...a: unknown[]) => sendLoginCode(...a),
  alertMd: (...a: unknown[]) => alertMd(...a),
}));

const recordAudit = vi.fn();

vi.mock("../src/services/auditLog", () => ({
  recordAudit: (...a: unknown[]) => recordAudit(...a),
}));

const isTrustedDevice = vi.fn();
const issueDeviceTrust = vi.fn();

vi.mock("../src/auth/trustedDevices", () => ({
  isTrustedDevice: (...a: unknown[]) => isTrustedDevice(...a),
  issueDeviceTrust: (...a: unknown[]) => issueDeviceTrust(...a),
}));

// Admin-issued one-time login bypass — mocked at the same module boundary
// as otp/recoveryCodes above; its own internals (hashing, expiry,
// single-use) have dedicated unit tests in auth.loginBypass.test.ts.
const hasActiveBypassCode = vi.fn(() => false);
const consumeBypassCode = vi.fn();

vi.mock("../src/auth/loginBypass", () => ({
  hasActiveBypassCode: (...a: unknown[]) => hasActiveBypassCode(...a),
  consumeBypassCode: (...a: unknown[]) => consumeBypassCode(...a),
}));

// Multi-person accounts' allowlist greyout — mocked so chooseIdentity
// tests are deterministic regardless of the real .env's LIVE_SEND_*
// values (liveSendGate.test.ts covers the real parsing logic in
// isolation).
const canReceiveLoginCode = vi.fn(() => false);

vi.mock("../src/services/liveSendGate", () => ({
  canReceiveLoginCode: (...a: unknown[]) => canReceiveLoginCode(...a),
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

    const res = await request(app)
      .post("/api/auth/refresh")
      .set("Cookie", `refresh_token=${token}; csrf_token=matching-csrf`)
      .set("X-CSRF-Token", "matching-csrf");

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

    const res = await request(app)
      .post("/api/auth/refresh")
      .set("Cookie", `refresh_token=${staleToken}; csrf_token=matching-csrf`)
      .set("X-CSRF-Token", "matching-csrf");

    expect(res.status).toBe(401);
    expect(res.body).toEqual({ error: "Session invalidated — please log in again" });
  });

  it("refresh is REJECTED when the CSRF header doesn't match the cookie, even with a perfectly valid refresh token", async () => {
    getUser.mockReturnValue({ role: "desk4", name: "Desk Four", tokenVersion: 2 });
    const { default: app } = await import("../src/app");
    const token = signRefreshToken("desk4", 2);

    const res = await request(app)
      .post("/api/auth/refresh")
      .set("Cookie", `refresh_token=${token}; csrf_token=real-token`)
      .set("X-CSRF-Token", "forged-token");

    expect(res.status).toBe(403);
    expect(res.body).toEqual({ error: "Invalid or missing CSRF token" });
  });

  it("refresh rotates both the refresh token (fresh lastActivityAt) and the CSRF token on success", async () => {
    getUser.mockReturnValue({ role: "desk4", name: "Desk Four", tokenVersion: 2 });
    const { default: app } = await import("../src/app");
    const token = signRefreshToken("desk4", 2, Date.now() - 60000);

    const res = await request(app)
      .post("/api/auth/refresh")
      .set("Cookie", `refresh_token=${token}; csrf_token=matching-csrf`)
      .set("X-CSRF-Token", "matching-csrf");

    expect(res.status).toBe(200);
    const newRefreshToken = extractRefreshToken(res);
    expect(newRefreshToken).not.toBe(token);
    expect(verifyRefreshToken(newRefreshToken).lastActivityAt).toBeGreaterThan(Date.now() - 5000);
    const cookies = (res.headers["set-cookie"] as unknown as string[]) ?? [];
    expect(cookies.some((c) => c.startsWith("csrf_token="))).toBe(true);
  });

  it("refresh rejects a stale session once lastActivityAt is more than 30 minutes old (idle logout backstop)", async () => {
    getUser.mockReturnValue({ role: "desk4", name: "Desk Four", tokenVersion: 2 });
    const { default: app } = await import("../src/app");
    const idleToken = signRefreshToken("desk4", 2, Date.now() - 31 * 60 * 1000);

    const res = await request(app)
      .post("/api/auth/refresh")
      .set("Cookie", `refresh_token=${idleToken}; csrf_token=matching-csrf`)
      .set("X-CSRF-Token", "matching-csrf");

    expect(res.status).toBe(401);
    expect(res.body).toEqual({ error: "Session expired due to inactivity — please log in again." });
  });

  it("refresh still succeeds just under the 30-minute idle window", async () => {
    getUser.mockReturnValue({ role: "desk4", name: "Desk Four", tokenVersion: 2 });
    const { default: app } = await import("../src/app");
    const freshEnoughToken = signRefreshToken("desk4", 2, Date.now() - 29 * 60 * 1000);

    const res = await request(app)
      .post("/api/auth/refresh")
      .set("Cookie", `refresh_token=${freshEnoughToken}; csrf_token=matching-csrf`)
      .set("X-CSRF-Token", "matching-csrf");

    expect(res.status).toBe(200);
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

    const res = await request(app)
      .post("/api/auth/refresh")
      .set("Cookie", `refresh_token=${token}; csrf_token=matching-csrf`)
      .set("X-CSRF-Token", "matching-csrf");

    expect(res.status).toBe(401);
    expect(res.body).toEqual({ error: "This account has been disabled. Contact an administrator." });
  });
});

// Email-code login verification — LOGIN_EMAIL_CODE_MODE=every_login.
describe("auth routes — LOGIN_EMAIL_CODE_MODE=every_login", () => {
  const ORIGINAL_ENV = { ...process.env };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
    process.env.LOGIN_EMAIL_CODE_MODE = "every_login";
    // Per-person enforcement defaults to nobody (own describe block
    // below) — these tests are about the MODE itself, so enforce
    // everyone here to keep their original, pre-enforcement-feature
    // behavior and intent.
    process.env.LOGIN_EMAIL_CODE_ENFORCED_EMAILS = "*";
  });

  afterEach(() => {
    vi.restoreAllMocks();
    process.env = { ...ORIGINAL_ENV };
  });

  it(
    "a correct password returns pendingTwoFactor + a loginToken, never a real session, after sending a code",
    async () => {
      getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", people: [{ id: "p1", name: "Desk One", email: "desk1@permaweld.com" }] });
      sendLoginCode.mockResolvedValue({ success: true, message: "sent" });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

      expect(res.status).toBe(200);
      expect(res.body.pendingTwoFactor).toBe(true);
      expect(typeof res.body.loginToken).toBe("string");
      expect(res.body.accessToken).toBeUndefined();
      expect(res.headers["set-cookie"]).toBeUndefined();
      expect(sendLoginCode).toHaveBeenCalledWith("desk1@permaweld.com", "654321");
      expect(issueCode).toHaveBeenCalledWith("desk1", "654321");
    },
    15000
  );

  it(
    "never includes the raw code anywhere in the JSON response",
    async () => {
      getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", people: [{ id: "p1", name: "Desk One", email: "desk1@permaweld.com" }] });
      sendLoginCode.mockResolvedValue({ success: true, message: "sent" });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

      expect(JSON.stringify(res.body)).not.toContain("654321");
    },
    15000
  );

  it(
    "blocks login with no email on file for the (auto-resolved, single) person, never calling sendLoginCode, and alerts md",
    async () => {
      getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", people: [{ id: "p1", name: "Desk One" }] });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

      expect(res.status).toBe(403);
      expect(res.body).toEqual({ error: "No email is on file for this person. Contact your administrator." });
      expect(sendLoginCode).not.toHaveBeenCalled();
      expect(alertMd).toHaveBeenCalled();
      expect(recordAudit).toHaveBeenCalledWith("system", "login.blocked_no_email", { username: "desk1", person_id: "p1", person_name: "Desk One" });
    },
    15000
  );

  it(
    "blocks login with no people configured at all (0-person account), same generic block",
    async () => {
      getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt" });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

      expect(res.status).toBe(403);
      expect(res.body).toEqual({ error: "No email is on file for this person. Contact your administrator." });
      expect(sendLoginCode).not.toHaveBeenCalled();
    },
    15000
  );

  it(
    "blocks login when the code can't be delivered (allowlist/live-send/SMTP failure), never issuing a pending code",
    async () => {
      getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", people: [{ id: "p1", name: "Desk One", email: "desk1@permaweld.com" }] });
      sendLoginCode.mockResolvedValue({ success: false, message: "blocked: not in allowlist" });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

      expect(res.status).toBe(403);
      expect(res.body).toEqual({ error: "Unable to send your login code right now. Contact your administrator." });
      expect(issueCode).not.toHaveBeenCalled();
      expect(alertMd).toHaveBeenCalled();
      expect(recordAudit).toHaveBeenCalledWith("system", "login.blocked_code_undeliverable", { username: "desk1", person_id: "p1", person_name: "Desk One" });
    },
    15000
  );
});

// Multi-person accounts — "Who are you?" when an account has more than
// one person, auto-resolve when it has exactly one.
describe("auth routes — multi-person accounts (chooseIdentity)", () => {
  const ORIGINAL_ENV = { ...process.env };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    process.env = { ...ORIGINAL_ENV };
  });

  it(
    "returns chooseIdentity with every person's name (never their email) when more than one exists",
    async () => {
      getUser.mockReturnValue({
        password: bcryptHashFor("correctpw"), role: "md", name: "MD Account", desk: "Office", hashAlg: "bcrypt",
        people: [{ id: "p1", name: "Demo Person 02", email: "demo.person02@example.com" }, { id: "p2", name: "Priyanshu", email: "priya@permaweld.com" }],
      });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "md", password: "correctpw" });

      expect(res.status).toBe(200);
      expect(res.body.chooseIdentity).toBe(true);
      expect(typeof res.body.accountToken).toBe("string");
      expect(JSON.stringify(res.body)).not.toContain("permaweld.com");
    },
    15000
  );

  // Urgent fix, 2026-12-03: `available` used to be `canReceiveLoginCode(p.email)`
  // alone — the SEND allowlist, not whether a code is even required. With
  // LOGIN_EMAIL_CODE_MODE off (no code ever required for anyone), every
  // person not on LIVE_SEND_ALLOWED_RECIPIENTS still showed greyed out —
  // on this real app, that meant only Priyanshu could ever pick himself on
  // any desk, since he was the only allowlisted address. The two tests
  // below pin canReceiveLoginCode to always-false (nobody could ever
  // receive a code), to prove availability no longer depends on it except
  // for a person OTP is actually enforced for.
  it(
    "OTP mode off: every person is selectable regardless of the send allowlist",
    async () => {
      process.env.LOGIN_EMAIL_CODE_MODE = "off";
      canReceiveLoginCode.mockReturnValue(false);
      getUser.mockReturnValue({
        password: bcryptHashFor("correctpw"), role: "desk1", name: "Sales Team", desk: "Sales", hashAlg: "bcrypt",
        people: [{ id: "p1", name: "Lijo", email: "lijo@permaweld.com" }, { id: "p2", name: "Priyanshu", email: "priyanshu@permaweld.com" }],
      });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

      expect(res.body.people).toEqual([
        { id: "p1", name: "Lijo", available: true },
        { id: "p2", name: "Priyanshu", available: true },
      ]);
    },
    15000
  );

  it(
    "OTP enforced for one person's email only: the allowlist rule applies to them alone, everyone else stays selectable",
    async () => {
      process.env.LOGIN_EMAIL_CODE_MODE = "every_login";
      process.env.LOGIN_EMAIL_CODE_ENFORCED_EMAILS = "mani@permaweld.com";
      // Nobody can actually receive a code right now (mirrors a real send
      // allowlist with only an unrelated address on it) — Mani is enforced
      // and therefore correctly blocked; Lijo is not enforced and must stay
      // selectable even though the same "nobody can receive a code" is true
      // for him too.
      canReceiveLoginCode.mockReturnValue(false);
      getUser.mockReturnValue({
        password: bcryptHashFor("correctpw"), role: "desk2", name: "Tender Team", desk: "Tender", hashAlg: "bcrypt",
        people: [{ id: "p1", name: "Mani", email: "mani@permaweld.com" }, { id: "p2", name: "Lijo", email: "lijo@permaweld.com" }],
      });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk2", password: "correctpw" });

      expect(res.body.people).toEqual([
        { id: "p1", name: "Mani", available: false },
        { id: "p2", name: "Lijo", available: true },
      ]);
    },
    15000
  );

  it(
    "OTP enforced for one person whose email IS allowlisted: that person stays selectable too",
    async () => {
      process.env.LOGIN_EMAIL_CODE_MODE = "every_login";
      process.env.LOGIN_EMAIL_CODE_ENFORCED_EMAILS = "mani@permaweld.com";
      canReceiveLoginCode.mockImplementation((email: string) => email === "mani@permaweld.com");
      getUser.mockReturnValue({
        password: bcryptHashFor("correctpw"), role: "desk2", name: "Tender Team", desk: "Tender", hashAlg: "bcrypt",
        people: [{ id: "p1", name: "Mani", email: "mani@permaweld.com" }, { id: "p2", name: "Lijo", email: "lijo@permaweld.com" }],
      });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk2", password: "correctpw" });

      expect(res.body.people).toEqual([
        { id: "p1", name: "Mani", available: true },
        { id: "p2", name: "Lijo", available: true },
      ]);
    },
    15000
  );

  it(
    "auto-resolves and logs in directly when exactly one person exists — no chooser",
    async () => {
      getUser.mockReturnValue({
        password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One Account", desk: "Sales", hashAlg: "bcrypt",
        people: [{ id: "p1", name: "Lizo" }],
      });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

      expect(res.status).toBe(200);
      expect(res.body.chooseIdentity).toBeUndefined();
      expect(res.body.accessToken).toBeTruthy();
      expect(res.body.user.name).toBe("Lizo");
    },
    15000
  );

  it(
    "POST /choose-person completes the login as the selected person",
    async () => {
      getUser.mockReturnValue({
        role: "md", name: "MD Account", desk: "Office",
        people: [{ id: "p1", name: "Demo Person 02" }, { id: "p2", name: "Priyanshu" }],
      });
      const { default: app } = await import("../src/app");
      const { signIdentityPendingToken } = await import("../src/auth/jwt");
      const accountToken = signIdentityPendingToken("md");

      const res = await request(app).post("/api/auth/choose-person").send({ accountToken, personId: "p2" });

      expect(res.status).toBe(200);
      expect(res.body.accessToken).toBeTruthy();
      expect(res.body.user.name).toBe("Priyanshu");
      expect(recordLogin).toHaveBeenCalledWith("md", "md", "Priyanshu", "success");
    },
    15000
  );

  it("POST /choose-person rejects a personId that doesn't belong to the account", async () => {
    getUser.mockReturnValue({ role: "md", name: "MD Account", people: [{ id: "p1", name: "Demo Person 02" }] });
    const { default: app } = await import("../src/app");
    const { signIdentityPendingToken } = await import("../src/auth/jwt");
    const accountToken = signIdentityPendingToken("md");

    const res = await request(app).post("/api/auth/choose-person").send({ accountToken, personId: "not-a-real-person" });

    expect(res.status).toBe(400);
  });

  it("POST /choose-person rejects an invalid/expired accountToken", async () => {
    const { default: app } = await import("../src/app");

    const res = await request(app).post("/api/auth/choose-person").send({ accountToken: "garbage", personId: "p1" });

    expect(res.status).toBe(401);
  });
});

// LOGIN_EMAIL_CODE_MODE=new_device.
describe("auth routes — LOGIN_EMAIL_CODE_MODE=new_device", () => {
  const ORIGINAL_ENV = { ...process.env };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
    process.env.LOGIN_EMAIL_CODE_MODE = "new_device";
    // See the every_login block above for why this is set to everyone.
    process.env.LOGIN_EMAIL_CODE_ENFORCED_EMAILS = "*";
  });

  afterEach(() => {
    vi.restoreAllMocks();
    process.env = { ...ORIGINAL_ENV };
  });

  it(
    "skips the code entirely and issues a real session when the device is already trusted",
    async () => {
      getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", people: [{ id: "p1", name: "Desk One", email: "desk1@permaweld.com" }] });
      isTrustedDevice.mockReturnValue(true);
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" }).set("Cookie", "device_token=sometoken");

      expect(res.status).toBe(200);
      expect(res.body.pendingTwoFactor).toBeUndefined();
      expect(res.body.accessToken).toBeTruthy();
      expect(sendLoginCode).not.toHaveBeenCalled();
    },
    15000
  );

  it(
    "requires a code when the device is not trusted",
    async () => {
      getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", people: [{ id: "p1", name: "Desk One", email: "desk1@permaweld.com" }] });
      isTrustedDevice.mockReturnValue(false);
      sendLoginCode.mockResolvedValue({ success: true, message: "sent" });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

      expect(res.status).toBe(200);
      expect(res.body.pendingTwoFactor).toBe(true);
    },
    15000
  );
});

// Per-person OTP enforcement (owner request, 2026-11-27) — narrows WHO a
// configured LOGIN_EMAIL_CODE_MODE actually applies to, via
// LOGIN_EMAIL_CODE_ENFORCED_EMAILS. Always tested against every_login
// (the strictest mode — no trusted-device escape hatch to muddy whether
// a skip came from the mode or the enforcement list).
describe("auth routes — LOGIN_EMAIL_CODE_ENFORCED_EMAILS (per-person enforcement)", () => {
  const ORIGINAL_ENV = { ...process.env };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
    process.env.LOGIN_EMAIL_CODE_MODE = "every_login";
  });

  afterEach(() => {
    vi.restoreAllMocks();
    process.env = { ...ORIGINAL_ENV };
  });

  it("logs straight in with password only when the enforced-emails list is unset (safe default), even with every_login configured", async () => {
    delete process.env.LOGIN_EMAIL_CODE_ENFORCED_EMAILS;
    getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", people: [{ id: "p1", name: "Desk One", email: "desk1@permaweld.com" }] });
    const { default: app } = await import("../src/app");

    const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

    expect(res.status).toBe(200);
    expect(res.body.pendingTwoFactor).toBeUndefined();
    expect(res.body.accessToken).toBeTruthy();
    expect(sendLoginCode).not.toHaveBeenCalled();
  });

  it("logs straight in with password only for a person NOT on the enforced-emails list", async () => {
    process.env.LOGIN_EMAIL_CODE_ENFORCED_EMAILS = "someone-else@permaweld.com";
    getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", people: [{ id: "p1", name: "Desk One", email: "desk1@permaweld.com" }] });
    const { default: app } = await import("../src/app");

    const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

    expect(res.status).toBe(200);
    expect(res.body.pendingTwoFactor).toBeUndefined();
    expect(res.body.accessToken).toBeTruthy();
    expect(sendLoginCode).not.toHaveBeenCalled();
  });

  it("requires a code for a person whose email IS on the enforced-emails list, case-insensitively", async () => {
    process.env.LOGIN_EMAIL_CODE_ENFORCED_EMAILS = "Desk1@Permaweld.com";
    getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", people: [{ id: "p1", name: "Desk One", email: "desk1@permaweld.com" }] });
    sendLoginCode.mockResolvedValue({ success: true, message: "sent" });
    const { default: app } = await import("../src/app");

    const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

    expect(res.status).toBe(200);
    expect(res.body.pendingTwoFactor).toBe(true);
    expect(sendLoginCode).toHaveBeenCalledWith("desk1@permaweld.com", "654321");
  });

  it('"*" requires a code for every person, including one not explicitly listed', async () => {
    process.env.LOGIN_EMAIL_CODE_ENFORCED_EMAILS = "*";
    getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", people: [{ id: "p1", name: "Desk One", email: "desk1@permaweld.com" }] });
    sendLoginCode.mockResolvedValue({ success: true, message: "sent" });
    const { default: app } = await import("../src/app");

    const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

    expect(res.status).toBe(200);
    expect(res.body.pendingTwoFactor).toBe(true);
  });

  it("a desk user not on the enforced list is never blocked even with no email on file", async () => {
    delete process.env.LOGIN_EMAIL_CODE_ENFORCED_EMAILS;
    getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", people: [{ id: "p1", name: "Desk One" }] });
    const { default: app } = await import("../src/app");

    const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

    expect(res.status).toBe(200);
    expect(res.body.accessToken).toBeTruthy();
  });
});

// Admin-issued one-time login bypass (owner request, 2026-11-27) — an
// md-shared code can rescue a person who'd otherwise be blocked at
// /login, letting them reach the code-entry step without a real emailed
// OTP. Always tested against every_login + enforced "*" so the rescue
// path is exercised the same way the normal blocking tests above are.
describe("auth routes — admin-issued login bypass rescues a blocked /login", () => {
  const ORIGINAL_ENV = { ...process.env };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
    process.env.LOGIN_EMAIL_CODE_MODE = "every_login";
    process.env.LOGIN_EMAIL_CODE_ENFORCED_EMAILS = "*";
  });

  afterEach(() => {
    vi.restoreAllMocks();
    process.env = { ...ORIGINAL_ENV };
  });

  it("issues a pendingTwoFactor loginToken for a person with NO email on file when an active bypass exists, never blocking", async () => {
    hasActiveBypassCode.mockReturnValue(true);
    getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", people: [{ id: "p1", name: "Desk One" }] });
    const { default: app } = await import("../src/app");

    const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

    expect(res.status).toBe(200);
    expect(res.body.pendingTwoFactor).toBe(true);
    expect(sendLoginCode).not.toHaveBeenCalled();
    expect(alertMd).not.toHaveBeenCalled();
  });

  it("issues a pendingTwoFactor loginToken when the emailed code fails to send but an active bypass exists", async () => {
    hasActiveBypassCode.mockReturnValue(true);
    getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", people: [{ id: "p1", name: "Desk One", email: "desk1@permaweld.com" }] });
    sendLoginCode.mockResolvedValue({ success: false, message: "blocked: not in allowlist" });
    const { default: app } = await import("../src/app");

    const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

    expect(res.status).toBe(200);
    expect(res.body.pendingTwoFactor).toBe(true);
    expect(issueCode).not.toHaveBeenCalled();
    expect(alertMd).not.toHaveBeenCalled();
  });

  it("still blocks a person with no email and no active bypass (unchanged default behavior)", async () => {
    hasActiveBypassCode.mockReturnValue(false);
    getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", people: [{ id: "p1", name: "Desk One" }] });
    const { default: app } = await import("../src/app");

    const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

    expect(res.status).toBe(403);
    expect(res.body).toEqual({ error: "No email is on file for this person. Contact your administrator." });
  });
});

// POST /verify-code.
describe("auth routes — POST /verify-code", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("issues a real session on a correct code", async () => {
    getUser.mockReturnValue({ role: "desk1", name: "Desk One", desk: "Sales", tokenVersion: 1 });
    verifyAttempt.mockResolvedValue({ ok: true });
    const { default: app } = await import("../src/app");
    const { signPendingTwoFactorToken } = await import("../src/auth/jwt");
    const loginToken = signPendingTwoFactorToken("desk1");

    const res = await request(app).post("/api/auth/verify-code").send({ loginToken, code: "654321" });

    expect(res.status).toBe(200);
    expect(res.body.accessToken).toBeTruthy();
    expect(recordLogin).toHaveBeenCalledWith("desk1", "desk1", "Desk One", "success");
  });

  it("sets a trusted-device cookie only in new_device mode", async () => {
    const ORIGINAL_ENV = { ...process.env };
    process.env.LOGIN_EMAIL_CODE_MODE = "new_device";
    getUser.mockReturnValue({ role: "desk1", name: "Desk One Account", desk: "Sales", people: [{ id: "p1", name: "Desk One" }] });
    verifyAttempt.mockResolvedValue({ ok: true });
    issueDeviceTrust.mockReturnValue("a-real-device-token");
    const { default: app } = await import("../src/app");
    const { signPendingTwoFactorToken } = await import("../src/auth/jwt");
    const loginToken = signPendingTwoFactorToken("desk1", "p1");

    const res = await request(app).post("/api/auth/verify-code").send({ loginToken, code: "654321" });

    expect(issueDeviceTrust).toHaveBeenCalledWith("desk1", "p1", expect.any(String));
    const cookies = (res.headers["set-cookie"] as unknown as string[]) ?? [];
    expect(cookies.some((c) => c.startsWith("device_token=a-real-device-token"))).toBe(true);
    process.env = ORIGINAL_ENV;
  });

  it("rejects an invalid/expired loginToken", async () => {
    const { default: app } = await import("../src/app");

    const res = await request(app).post("/api/auth/verify-code").send({ loginToken: "garbage", code: "654321" });

    expect(res.status).toBe(401);
    expect(verifyAttempt).not.toHaveBeenCalled();
  });

  it("returns a generic 'Incorrect code' for a wrong code, never revealing attempts remaining", async () => {
    verifyAttempt.mockResolvedValue({ ok: false, reason: "incorrect" });
    const { default: app } = await import("../src/app");
    const { signPendingTwoFactorToken } = await import("../src/auth/jwt");
    const loginToken = signPendingTwoFactorToken("desk1");

    const res = await request(app).post("/api/auth/verify-code").send({ loginToken, code: "000000" });

    expect(res.status).toBe(401);
    expect(res.body).toEqual({ error: "Incorrect code." });
  });

  it("returns a clear message after the 5th wrong attempt invalidates the code", async () => {
    verifyAttempt.mockResolvedValue({ ok: false, reason: "too_many_attempts" });
    const { default: app } = await import("../src/app");
    const { signPendingTwoFactorToken } = await import("../src/auth/jwt");
    const loginToken = signPendingTwoFactorToken("desk1");

    const res = await request(app).post("/api/auth/verify-code").send({ loginToken, code: "000000" });

    expect(res.status).toBe(401);
    expect(res.body).toEqual({ error: "Too many incorrect attempts — request a new code." });
  });

  it("rejects a disabled account even with the correct code", async () => {
    getUser.mockReturnValue({ role: "desk1", name: "Desk One", desk: "Sales", active: false });
    verifyAttempt.mockResolvedValue({ ok: true });
    const { default: app } = await import("../src/app");
    const { signPendingTwoFactorToken } = await import("../src/auth/jwt");
    const loginToken = signPendingTwoFactorToken("desk1");

    const res = await request(app).post("/api/auth/verify-code").send({ loginToken, code: "654321" });

    expect(res.status).toBe(401);
    expect(res.body).toEqual({ error: "This account has been disabled. Contact an administrator." });
  });

  // Admin-issued one-time login bypass — checked first, ahead of the
  // emailed OTP, scoped to the exact person the loginToken carries.
  it("completes login with a valid bypass code, never touching the emailed-OTP verifier", async () => {
    getUser.mockReturnValue({ role: "desk1", name: "Desk One", desk: "Sales", people: [{ id: "p1", name: "Desk One" }] });
    consumeBypassCode.mockResolvedValue(true);
    const { default: app } = await import("../src/app");
    const { signPendingTwoFactorToken } = await import("../src/auth/jwt");
    const loginToken = signPendingTwoFactorToken("desk1", "p1");

    const res = await request(app).post("/api/auth/verify-code").send({ loginToken, code: "222222" });

    expect(res.status).toBe(200);
    expect(consumeBypassCode).toHaveBeenCalledWith("desk1", "p1", "222222");
    expect(verifyAttempt).not.toHaveBeenCalled();
    expect(clearCode).toHaveBeenCalledWith("desk1");
  });

  it("also trusts the device after a successful bypass code, in new_device mode", async () => {
    const ORIGINAL_ENV = { ...process.env };
    process.env.LOGIN_EMAIL_CODE_MODE = "new_device";
    getUser.mockReturnValue({ role: "desk1", name: "Desk One", desk: "Sales", people: [{ id: "p1", name: "Desk One" }] });
    consumeBypassCode.mockResolvedValue(true);
    issueDeviceTrust.mockReturnValue("a-real-device-token");
    const { default: app } = await import("../src/app");
    const { signPendingTwoFactorToken } = await import("../src/auth/jwt");
    const loginToken = signPendingTwoFactorToken("desk1", "p1");

    const res = await request(app).post("/api/auth/verify-code").send({ loginToken, code: "222222" });

    expect(res.status).toBe(200);
    expect(issueDeviceTrust).toHaveBeenCalledWith("desk1", "p1", expect.any(String));
    process.env = ORIGINAL_ENV;
  });

  it("falls through to the normal emailed-code check when no bypass code matches", async () => {
    getUser.mockReturnValue({ role: "desk1", name: "Desk One", desk: "Sales", people: [{ id: "p1", name: "Desk One" }] });
    consumeBypassCode.mockResolvedValue(false);
    verifyAttempt.mockResolvedValue({ ok: true });
    const { default: app } = await import("../src/app");
    const { signPendingTwoFactorToken } = await import("../src/auth/jwt");
    const loginToken = signPendingTwoFactorToken("desk1", "p1");

    const res = await request(app).post("/api/auth/verify-code").send({ loginToken, code: "654321" });

    expect(res.status).toBe(200);
    expect(verifyAttempt).toHaveBeenCalledWith("desk1", "654321");
  });
});

// POST /resend-code.
describe("auth routes — POST /resend-code", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("resends a fresh code when allowed", async () => {
    canResend.mockReturnValue({ ok: true });
    getUser.mockReturnValue({ role: "desk1", name: "Desk One", people: [{ id: "p1", name: "Desk One", email: "desk1@permaweld.com" }] });
    sendLoginCode.mockResolvedValue({ success: true, message: "sent" });
    const { default: app } = await import("../src/app");
    const { signPendingTwoFactorToken } = await import("../src/auth/jwt");
    const loginToken = signPendingTwoFactorToken("desk1", "p1");

    const res = await request(app).post("/api/auth/resend-code").send({ loginToken });

    expect(res.status).toBe(200);
    expect(resendCodeFn).toHaveBeenCalledWith("desk1", "654321");
  });

  it("returns a 429 with the retry time during the 60s cooldown", async () => {
    canResend.mockReturnValue({ ok: false, reason: "cooldown", retryAfterSeconds: 42 });
    const { default: app } = await import("../src/app");
    const { signPendingTwoFactorToken } = await import("../src/auth/jwt");
    const loginToken = signPendingTwoFactorToken("desk1");

    const res = await request(app).post("/api/auth/resend-code").send({ loginToken });

    expect(res.status).toBe(429);
    expect(res.body.error).toContain("42s");
  });

  it("returns a 429 once the 3/hour resend budget is exhausted", async () => {
    canResend.mockReturnValue({ ok: false, reason: "rate_limited", retryAfterSeconds: 1800 });
    const { default: app } = await import("../src/app");
    const { signPendingTwoFactorToken } = await import("../src/auth/jwt");
    const loginToken = signPendingTwoFactorToken("desk1");

    const res = await request(app).post("/api/auth/resend-code").send({ loginToken });

    expect(res.status).toBe(429);
    expect(resendCodeFn).not.toHaveBeenCalled();
  });

  it("rejects an invalid/expired loginToken", async () => {
    const { default: app } = await import("../src/app");

    const res = await request(app).post("/api/auth/resend-code").send({ loginToken: "garbage" });

    expect(res.status).toBe(401);
    expect(canResend).not.toHaveBeenCalled();
  });
});

// Account lockout — 5 wrong passwords locks for 15 minutes (loginSecurity.ts).
describe("auth routes — account lockout", () => {
  const ORIGINAL_ENV = { ...process.env };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
    // Explicit, not ambient — these tests care about lockout, not
    // LOGIN_EMAIL_CODE_MODE, so pin it to "off" rather than depending on
    // whatever a previous describe block's own env mutation left behind.
    process.env.LOGIN_EMAIL_CODE_MODE = "off";
  });

  afterEach(() => {
    vi.restoreAllMocks();
    process.env = { ...ORIGINAL_ENV };
  });

  it(
    "a locked account gets the generic invalid-credentials message even with the CORRECT password",
    async () => {
      getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", lockedUntil: Date.now() + 10 * 60 * 1000 });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

      expect(res.status).toBe(401);
      expect(res.body).toEqual({ error: "Invalid username or password" });
    },
    15000
  );

  it(
    "a wrong password records a failed attempt via loginSecurity",
    async () => {
      getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt" });
      const { default: app } = await import("../src/app");

      await request(app).post("/api/auth/login").send({ username: "desk1", password: "wrongpw" });

      expect(updateUser).toHaveBeenCalledWith("desk1", { failedPasswordCount: 1 });
    },
    15000
  );

  it(
    "a correct password clears any prior failed-attempt count",
    async () => {
      getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", failedPasswordCount: 3 });
      const { default: app } = await import("../src/app");

      await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

      expect(updateUser).toHaveBeenCalledWith("desk1", { failedPasswordCount: 0, lockedUntil: undefined });
    },
    15000
  );

  it(
    "an expired lock (lockedUntil in the past) no longer blocks login",
    async () => {
      getUser.mockReturnValue({ password: bcryptHashFor("correctpw"), role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt", lockedUntil: Date.now() - 1000 });
      const { default: app } = await import("../src/app");

      const res = await request(app).post("/api/auth/login").send({ username: "desk1", password: "correctpw" });

      expect(res.status).toBe(200);
    },
    15000
  );
});

// CSRF (server/src/middleware/csrf.ts) — double-submit cookie on the two
// routes authenticated solely by the refresh cookie.
describe("auth routes — CSRF on /logout", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("logs out and clears both cookies when the CSRF token matches", async () => {
    const { default: app } = await import("../src/app");

    const res = await request(app)
      .post("/api/auth/logout")
      .set("Cookie", "refresh_token=sometoken; csrf_token=matching-csrf")
      .set("X-CSRF-Token", "matching-csrf");

    expect(res.status).toBe(200);
    const cookies = (res.headers["set-cookie"] as unknown as string[]) ?? [];
    expect(cookies.some((c) => c.startsWith("refresh_token=;"))).toBe(true);
    expect(cookies.some((c) => c.startsWith("csrf_token=;"))).toBe(true);
  });

  it("rejects logout with a 403 when the CSRF header is missing", async () => {
    const { default: app } = await import("../src/app");

    const res = await request(app).post("/api/auth/logout").set("Cookie", "refresh_token=sometoken; csrf_token=real-token");

    expect(res.status).toBe(403);
  });

  it("rejects logout with a 403 when the CSRF header doesn't match the cookie", async () => {
    const { default: app } = await import("../src/app");

    const res = await request(app)
      .post("/api/auth/logout")
      .set("Cookie", "refresh_token=sometoken; csrf_token=real-token")
      .set("X-CSRF-Token", "forged-token");

    expect(res.status).toBe(403);
  });
});

// md backup recovery codes.
describe("auth routes — POST /recovery-codes/generate", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("generates and returns a fresh batch for the calling md, audited", async () => {
    generateRecoveryCodes.mockResolvedValue(["abc1234567", "def8901234"]);
    const { default: app } = await import("../src/app");
    const token = signAccessToken({ username: "md1", role: "md", name: "MD One" });

    const res = await request(app).post("/api/auth/recovery-codes/generate").set("Authorization", `Bearer ${token}`);

    expect(res.status).toBe(200);
    expect(res.body.codes).toEqual(["abc1234567", "def8901234"]);
    expect(generateRecoveryCodes).toHaveBeenCalledWith("md1");
    // actor is the PERSON's name (the token's own `name` claim), not the
    // account username — multi-person accounts.
    expect(recordAudit).toHaveBeenCalledWith("MD One", "user.recovery_codes_generated", { target_username: "md1" });
  });

  it("returns 403 for a non-md role", async () => {
    const { default: app } = await import("../src/app");
    const token = signAccessToken({ username: "desk1", role: "desk1", name: "Desk One" });

    const res = await request(app).post("/api/auth/recovery-codes/generate").set("Authorization", `Bearer ${token}`);

    expect(res.status).toBe(403);
    expect(generateRecoveryCodes).not.toHaveBeenCalled();
  });

  it("returns 401 with no bearer token at all", async () => {
    const { default: app } = await import("../src/app");
    const res = await request(app).post("/api/auth/recovery-codes/generate");
    expect(res.status).toBe(401);
  });
});

describe("auth routes — POST /verify-code with an md recovery code", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.resetModules();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("completes login with a valid recovery code, never touching the emailed-OTP verifier", async () => {
    getUser.mockReturnValue({ role: "md", name: "MD One", desk: "Office" });
    consumeRecoveryCode.mockResolvedValue(true);
    const { default: app } = await import("../src/app");
    const { signPendingTwoFactorToken } = await import("../src/auth/jwt");
    const loginToken = signPendingTwoFactorToken("md1");

    const res = await request(app).post("/api/auth/verify-code").send({ loginToken, code: "abc1234567" });

    expect(res.status).toBe(200);
    expect(consumeRecoveryCode).toHaveBeenCalledWith("md1", "abc1234567");
    expect(verifyAttempt).not.toHaveBeenCalled();
    expect(clearCode).toHaveBeenCalledWith("md1");
  });

  it("rejects an invalid recovery code with the same generic message", async () => {
    getUser.mockReturnValue({ role: "md", name: "MD One", desk: "Office" });
    consumeRecoveryCode.mockResolvedValue(false);
    const { default: app } = await import("../src/app");
    const { signPendingTwoFactorToken } = await import("../src/auth/jwt");
    const loginToken = signPendingTwoFactorToken("md1");

    const res = await request(app).post("/api/auth/verify-code").send({ loginToken, code: "0000000000" });

    expect(res.status).toBe(401);
    expect(res.body).toEqual({ error: "Incorrect code." });
  });

  it("a recovery-code-shaped value from a NON-md user falls through to the normal (emailed) code check", async () => {
    getUser.mockReturnValue({ role: "desk1", name: "Desk One", desk: "Sales" });
    const { default: app } = await import("../src/app");
    const { signPendingTwoFactorToken } = await import("../src/auth/jwt");
    const loginToken = signPendingTwoFactorToken("desk1");

    await request(app).post("/api/auth/verify-code").send({ loginToken, code: "abc1234567" });

    expect(consumeRecoveryCode).not.toHaveBeenCalled();
    expect(verifyAttempt).toHaveBeenCalledWith("desk1", "abc1234567");
  });
});

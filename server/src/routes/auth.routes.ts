import bcrypt from "bcrypt";
import crypto from "crypto";
import { Router } from "express";
import { z } from "zod";
import { getUser, resetUserPassword } from "../auth/users";
import { recordLogin } from "../auth/loginHistory";
import { env } from "../config/env";
import {
  signAccessToken,
  signRefreshToken,
  signResetToken,
  signPendingTwoFactorToken,
  verifyPendingTwoFactorToken,
  verifyRefreshToken,
  verifyResetToken,
} from "../auth/jwt";
import { canResend, clearCode, generateCode, issueCode, resendCode, verifyAttempt } from "../auth/otp";
import { clearFailedPassword, isLocked, recordFailedPassword } from "../auth/loginSecurity";
import { isTrustedDevice, issueDeviceTrust } from "../auth/trustedDevices";
import { consumeRecoveryCode, generateRecoveryCodes, looksLikeRecoveryCode } from "../auth/recoveryCodes";
import { alertMd, sendLoginCode } from "../services/notify";
import { recordAudit } from "../services/auditLog";
import { validate } from "../middleware/validate";
import { requireAuth, requireRole } from "../middleware/auth";
import { CSRF_COOKIE, csrfCookieOpts, generateCsrfToken, requireCsrf } from "../middleware/csrf";

const router = Router();

const REFRESH_COOKIE = "refresh_token";
const DEVICE_COOKIE = "device_token";
// Idle logout — real enforcement is the frontend's own activity-tracked
// timer (next-app/hooks/use-idle-logout.ts); this is the server-side
// backstop, checked in /refresh below.
const IDLE_TIMEOUT_MS = 30 * 60 * 1000;
const cookieOpts = {
  httpOnly: true,
  secure: env.isProd,
  sameSite: "strict" as const,
  maxAge: 7 * 24 * 60 * 60 * 1000,
};
const deviceCookieOpts = {
  httpOnly: true,
  secure: env.isProd,
  sameSite: "strict" as const,
  maxAge: 30 * 24 * 60 * 60 * 1000,
};

function legacySha256(password: string): string {
  return crypto.createHash("sha256").update(password).digest("hex");
}

function issueSession(res: import("express").Response, username: string, role: string, name: string, tokenVersion: number) {
  // RBAC audit fix (2026-11-19, Fix 3) — the access token now carries the
  // same tokenVersion the refresh token already did, so requireAuth can
  // check it on every request, not just at /refresh.
  const accessToken = signAccessToken({ username, role, name, tokenVersion });
  res.cookie(REFRESH_COOKIE, signRefreshToken(username, tokenVersion), cookieOpts);
  // CSRF (middleware/csrf.ts) — a fresh double-submit token every time a
  // session is issued; /refresh rotates it again on every call, same as
  // the refresh token itself.
  res.cookie(CSRF_COOKIE, generateCsrfToken(), csrfCookieOpts);
  return { accessToken, user: { username, role, name } };
}

const loginSchema = z.object({ username: z.string().min(1), password: z.string().min(1) });

// Blocks login outright rather than ever silently skipping the required
// code — spec requirement. Used for both "no email on file" and "the
// code couldn't actually be delivered" (allowlist/live-send-disabled/SMTP
// failure, surfaced by notify.sendLoginCode's own {success,message}).
async function blockForUndeliverableCode(username: string, reason: string, auditAction: string): Promise<void> {
  await recordAudit("system", auditAction, { username });
  await alertMd(
    `Login blocked for "${username}": ${reason}. LOGIN_EMAIL_CODE_MODE requires a login code for this account, but it could not be delivered.`
  );
}

router.post("/login", validate(loginSchema), async (req, res) => {
  const { username, password } = req.body as z.infer<typeof loginSchema>;
  const user = getUser(username);
  if (!user) return res.status(401).json({ error: "Invalid username or password" });

  // Account lockout — checked before the password compare so a locked
  // account never even leaks whether THIS attempt's password was right;
  // same generic message either way (spec requirement).
  if (isLocked(user)) {
    recordLogin(username, user.role, user.name, "failed");
    return res.status(401).json({ error: "Invalid username or password" });
  }

  const isBcrypt = user.hashAlg === "bcrypt";
  const passwordOk = isBcrypt
    ? bcrypt.compareSync(password, user.password)
    : legacySha256(password) === user.password;

  if (!passwordOk) {
    recordFailedPassword(username);
    recordLogin(username, user.role, user.name, "failed");
    return res.status(401).json({ error: "Invalid username or password" });
  }
  clearFailedPassword(username);

  // RBAC audit fix (2026-11-19, Fix 2) — checked only AFTER the password
  // itself is confirmed correct, so a wrong-password guess never reveals
  // whether a disabled account even exists; a correct password on a
  // disabled account is the only case that gets this distinct message.
  if (user.active === false) {
    recordLogin(username, user.role, user.name, "failed");
    return res.status(401).json({ error: "This account has been disabled. Contact an administrator." });
  }

  if (!isBcrypt || user.needsReset) {
    // Legacy unsalted-SHA256 account — force a password reset before issuing a real session.
    const resetToken = signResetToken(username);
    return res.json({ mustReset: true, resetToken });
  }

  // Email-code login verification (LOGIN_EMAIL_CODE_MODE). "off" and an
  // already-trusted device (new_device mode only) both skip straight to
  // the real session, exactly like before this feature existed.
  const needsCode =
    env.loginEmailCodeMode === "every_login" ||
    (env.loginEmailCodeMode === "new_device" && !isTrustedDevice(username, req.cookies?.[DEVICE_COOKIE]));

  if (!needsCode) {
    recordLogin(username, user.role, user.name, "success");
    return res.json(issueSession(res, username, user.role, user.name, user.tokenVersion ?? 0));
  }

  if (!user.email) {
    await blockForUndeliverableCode(username, "no email on file", "login.blocked_no_email");
    return res.status(403).json({ error: "No email is on file for this account. Contact your administrator." });
  }

  const code = generateCode();
  const sendResult = await sendLoginCode(user.email, code);
  if (!sendResult.success) {
    await blockForUndeliverableCode(username, sendResult.message, "login.blocked_code_undeliverable");
    return res.status(403).json({ error: "Unable to send your login code right now. Contact your administrator." });
  }

  await issueCode(username, code);
  return res.json({ pendingTwoFactor: true, loginToken: signPendingTwoFactorToken(username) });
});

const verifyCodeSchema = z.object({ loginToken: z.string().min(1), code: z.string().min(1) });

router.post("/verify-code", validate(verifyCodeSchema), async (req, res) => {
  const { loginToken, code } = req.body as z.infer<typeof verifyCodeSchema>;
  let username: string;
  try {
    ({ username } = verifyPendingTwoFactorToken(loginToken));
  } catch {
    return res.status(401).json({ error: "Login session expired — please log in again." });
  }

  const user = getUser(username);
  if (!user) return res.status(401).json({ error: "Unknown user" });

  // md backup recovery codes — an alternative to the emailed OTP, never
  // the other way around (a non-md submitting a recovery-code-shaped
  // value just falls through to the normal "Incorrect code" path below).
  if (user.role === "md" && looksLikeRecoveryCode(code)) {
    const consumed = await consumeRecoveryCode(username, code);
    if (!consumed) return res.status(401).json({ error: "Incorrect code." });
    clearCode(username); // the pending emailed OTP, if any, is moot now
  } else {
    const result = await verifyAttempt(username, code);
    if (!result.ok) {
      const messages: Record<string, string> = {
        no_pending_code: "No pending login code — please log in again.",
        expired: "That code has expired — please log in again.",
        incorrect: "Incorrect code.",
        too_many_attempts: "Too many incorrect attempts — request a new code.",
      };
      const status = result.reason === "no_pending_code" || result.reason === "expired" ? 400 : 401;
      return res.status(status).json({ error: messages[result.reason] });
    }
  }

  if (user.active === false) {
    return res.status(401).json({ error: "This account has been disabled. Contact an administrator." });
  }

  if (env.loginEmailCodeMode === "new_device") {
    const deviceToken = issueDeviceTrust(username, req.headers["user-agent"]?.toString().slice(0, 200) ?? "Unknown device");
    res.cookie(DEVICE_COOKIE, deviceToken, deviceCookieOpts);
  }

  recordLogin(username, user.role, user.name, "success");
  return res.json(issueSession(res, username, user.role, user.name, user.tokenVersion ?? 0));
});

const resendCodeSchema = z.object({ loginToken: z.string().min(1) });

router.post("/resend-code", validate(resendCodeSchema), async (req, res) => {
  const { loginToken } = req.body as z.infer<typeof resendCodeSchema>;
  let username: string;
  try {
    ({ username } = verifyPendingTwoFactorToken(loginToken));
  } catch {
    return res.status(401).json({ error: "Login session expired — please log in again." });
  }

  const check = canResend(username);
  if (!check.ok) {
    const messages: Record<string, string> = {
      no_pending_code: "No pending login — please log in again.",
      cooldown: `Please wait ${check.retryAfterSeconds}s before requesting another code.`,
      rate_limited: "Too many code requests — please try again later.",
    };
    return res.status(check.reason === "no_pending_code" ? 400 : 429).json({ error: messages[check.reason] });
  }

  const user = getUser(username);
  if (!user || !user.email) {
    return res.status(403).json({ error: "No email is on file for this account. Contact your administrator." });
  }

  const code = generateCode();
  const sendResult = await sendLoginCode(user.email, code);
  if (!sendResult.success) {
    await blockForUndeliverableCode(username, sendResult.message, "login.blocked_code_undeliverable");
    return res.status(403).json({ error: "Unable to send your login code right now. Contact your administrator." });
  }

  await resendCode(username, code);
  return res.json({ status: "ok" });
});

const resetSchema = z.object({ resetToken: z.string().min(1), newPassword: z.string().min(8) });

router.post("/reset-password", validate(resetSchema), async (req, res) => {
  const { resetToken, newPassword } = req.body as z.infer<typeof resetSchema>;
  let username: string;
  try {
    ({ username } = verifyResetToken(resetToken));
  } catch {
    return res.status(401).json({ error: "Reset token invalid or expired" });
  }
  const user = getUser(username);
  if (!user) return res.status(404).json({ error: "User not found" });

  // RBAC audit fix (2026-11-19, Fix 2) — this path (a legacy SHA256
  // account's forced reset) ends in the same issueSession() every other
  // login does; a disabled account must not get a session out of it
  // either.
  if (user.active === false) {
    return res.status(401).json({ error: "This account has been disabled. Contact an administrator." });
  }

  const bcryptHash = await bcrypt.hash(newPassword, 12);
  const updated = resetUserPassword(username, bcryptHash);

  recordLogin(username, user.role, user.name, "success");
  return res.json(issueSession(res, username, updated.role, updated.name, updated.tokenVersion ?? 0));
});

router.post("/refresh", (req, res) => {
  const token = req.cookies?.[REFRESH_COOKIE];
  if (!token) return res.status(401).json({ error: "Missing refresh token" });
  // CSRF check runs AFTER the missing-cookie check above — an
  // unauthenticated client (no refresh cookie at all) gets the plain
  // "please log in" response, not a CSRF-specific one; a real forged
  // cross-site request always HAS the victim's refresh cookie attached
  // automatically by the browser, which is exactly the case this guards.
  const cookieCsrf = req.cookies?.[CSRF_COOKIE];
  const headerCsrf = req.headers["x-csrf-token"];
  if (!cookieCsrf || !headerCsrf || cookieCsrf !== headerCsrf) {
    return res.status(403).json({ error: "Invalid or missing CSRF token" });
  }
  try {
    const { username, tokenVersion, lastActivityAt } = verifyRefreshToken(token);
    const user = getUser(username);
    if (!user) return res.status(401).json({ error: "Unknown user" });
    // Idle logout (defense-in-depth — see IDLE_TIMEOUT_MS's own comment
    // above). Checked before the rotation below so an idle-expired
    // session is never silently extended.
    if (Date.now() - lastActivityAt > IDLE_TIMEOUT_MS) {
      res.clearCookie(REFRESH_COOKIE);
      res.clearCookie(CSRF_COOKIE);
      return res.status(401).json({ error: "Session expired due to inactivity — please log in again." });
    }
    // Real session-invalidation check: a password reset (self-service or
    // admin-triggered, see auth/users.ts's resetUserPassword()) bumps the
    // user's own tokenVersion — a refresh token minted BEFORE that reset
    // still carries the old version and is rejected here, forcing a real
    // re-login.
    //
    // RBAC audit fix (2026-11-19, Fix 3) — this used to be the ONLY
    // revocation check in an otherwise fully stateless JWT system, which
    // meant an already-issued access token kept working for its full
    // 15-minute life even after a reset/disable/delete. requireAuth
    // (middleware/auth.ts) now runs the equivalent check on every
    // request, not just here at /refresh — this check stays (refresh
    // tokens live 7 days, far longer than requireAuth's own 15-minute
    // access-token window, so a stale refresh token must still be caught
    // here too).
    if ((user.tokenVersion ?? 0) !== tokenVersion) {
      return res.status(401).json({ error: "Session invalidated — please log in again" });
    }
    // RBAC audit fix (2026-11-19, Fix 2) — a disabled user must not be
    // able to mint a fresh access token off a refresh token issued
    // before they were disabled.
    if (user.active === false) {
      return res.status(401).json({ error: "This account has been disabled. Contact an administrator." });
    }
    const accessToken = signAccessToken({ username, role: user.role, name: user.name, tokenVersion: user.tokenVersion ?? 0 });
    // Rotate the refresh token (fresh lastActivityAt) and the CSRF token
    // together on every successful refresh — same "touch on use" idea
    // trustedDevices.ts's lastUsedAt already applies to devices.
    res.cookie(REFRESH_COOKIE, signRefreshToken(username, tokenVersion, Date.now()), cookieOpts);
    res.cookie(CSRF_COOKIE, generateCsrfToken(), csrfCookieOpts);
    return res.json({ accessToken, user: { username, role: user.role, name: user.name } });
  } catch {
    return res.status(401).json({ error: "Refresh token invalid or expired" });
  }
});

router.post("/logout", requireCsrf, (_req, res) => {
  res.clearCookie(REFRESH_COOKIE);
  res.clearCookie(CSRF_COOKIE);
  res.json({ status: "ok" });
});

// md backup recovery codes — self-service only (an md generates their OWN
// codes, never another md's). Replaces any existing unused codes
// outright; the plaintext is returned exactly once, here, and never
// retrievable again — the caller must save them immediately.
router.post("/recovery-codes/generate", requireAuth, requireRole("md"), async (req, res) => {
  const username = req.user!.username;
  const codes = await generateRecoveryCodes(username);
  await recordAudit(username, "user.recovery_codes_generated", { target_username: username });
  res.json({ codes });
});

export default router;

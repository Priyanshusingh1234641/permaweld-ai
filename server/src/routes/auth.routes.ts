import bcrypt from "bcrypt";
import crypto from "crypto";
import { Router } from "express";
import { z } from "zod";
import { getUser, resetUserPassword, PersonRecord, UserRecord } from "../auth/users";
import { resolveAutoPerson } from "../auth/people";
import { recordLogin } from "../auth/loginHistory";
import { env, isLoginEmailCodeEnforced } from "../config/env";
import {
  signAccessToken,
  signRefreshToken,
  signResetToken,
  signPendingTwoFactorToken,
  signIdentityPendingToken,
  verifyPendingTwoFactorToken,
  verifyIdentityPendingToken,
  verifyRefreshToken,
  verifyResetToken,
} from "../auth/jwt";
import { canResend, clearCode, generateCode, issueCode, resendCode, verifyAttempt } from "../auth/otp";
import { clearFailedPassword, isLocked, recordFailedPassword } from "../auth/loginSecurity";
import { isTrustedDevice, issueDeviceTrust } from "../auth/trustedDevices";
import { consumeBypassCode, hasActiveBypassCode } from "../auth/loginBypass";
import { consumeRecoveryCode, generateRecoveryCodes, looksLikeRecoveryCode } from "../auth/recoveryCodes";
import { alertMd, sendLoginCode } from "../services/notify";
import { observeLoginCodeSend } from "../services/loginCodeObserver";
import { resetLoginRateLimitForUsername } from "../middleware/loginRateLimit";
import { canReceiveLoginCode } from "../services/liveSendGate";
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

// Multi-person accounts — the PERSON's own name once one is known,
// falling back to the account's shared name otherwise (0-person
// accounts, or a personId that no longer resolves because md removed
// that person after the token was minted). Used everywhere a session's
// display name is (re-)resolved, so a renamed/removed person is reflected
// immediately rather than carrying a stale name.
function resolveDisplayName(user: UserRecord, personId: string | undefined): string {
  if (!personId) return user.name;
  return user.people?.find((p) => p.id === personId)?.name ?? user.name;
}

function issueSession(res: import("express").Response, username: string, role: string, name: string, tokenVersion: number, personId?: string) {
  // RBAC audit fix (2026-11-19, Fix 3) — the access token now carries the
  // same tokenVersion the refresh token already did, so requireAuth can
  // check it on every request, not just at /refresh.
  const accessToken = signAccessToken({ username, role, name, tokenVersion, personId });
  res.cookie(REFRESH_COOKIE, signRefreshToken(username, tokenVersion, Date.now(), personId), cookieOpts);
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
async function blockForUndeliverableCode(
  username: string,
  person: PersonRecord | null,
  reason: string,
  auditAction: string
): Promise<void> {
  await recordAudit("system", auditAction, { username, person_id: person?.id, person_name: person?.name });
  await alertMd(
    `Login blocked for "${username}"${person ? ` (${person.name})` : ""}: ${reason}. LOGIN_EMAIL_CODE_MODE requires a login code, but it could not be delivered.`
  );
}

// Per-person OTP enforcement (owner request, 2026-11-27) — the mode check
// decides WHETHER a code is ever required at all; LOGIN_EMAIL_CODE_ENFORCED_EMAILS
// decides WHO it actually applies to. A person not on that list logs in with
// password only, exactly like today, regardless of mode. Shared by
// `proceedWithPerson` (the real gate, once a person is settled) AND the
// "Who are you?" picker below (deciding who looks selectable BEFORE any
// person is chosen) — they must use the exact same rule, never two
// independently-maintained copies of it.
function personNeedsLoginCode(req: import("express").Request, username: string, person: PersonRecord | null): boolean {
  return (
    isLoginEmailCodeEnforced(person?.email) &&
    (env.loginEmailCodeMode === "every_login" ||
      (env.loginEmailCodeMode === "new_device" && !isTrustedDevice(username, person?.id ?? null, req.cookies?.[DEVICE_COOKIE])))
  );
}

// Shared by /login's single-person-or-none auto path and /choose-person's
// explicit-selection path — everything AFTER a person (or the lack of
// one, for a 0-person account) is settled: decide whether a code is
// needed (mode + per-person trusted-device check), send it or block, or
// issue a real session outright.
async function proceedWithPerson(
  req: import("express").Request,
  res: import("express").Response,
  user: UserRecord,
  username: string,
  person: PersonRecord | null
) {
  const needsCode = personNeedsLoginCode(req, username, person);

  const displayName = person?.name ?? user.name;

  if (!needsCode) {
    recordLogin(username, user.role, displayName, "success");
    return res.json(issueSession(res, username, user.role, displayName, user.tokenVersion ?? 0, person?.id));
  }

  // Admin-issued one-time login bypass (server/src/auth/loginBypass.ts) —
  // an md-shared code can rescue a person who'd otherwise be blocked here
  // (no email on file, or whose emailed code fails to send). Existence
  // check only — the actual code is verified at /verify-code.
  const bypassActive = person?.id ? hasActiveBypassCode(username, person.id) : false;

  if (!person?.email && !bypassActive) {
    await blockForUndeliverableCode(username, person, "no email on file for this person", "login.blocked_no_email");
    return res.status(403).json({ error: "No email is on file for this person. Contact your administrator." });
  }

  if (person?.email) {
    const code = generateCode();
    const sendResult = await sendLoginCode(person.email, code);
    // INCIDENT FIX, 2026-12-07 — record every attempt, success or not,
    // and alert the owner on failure. Before this, a login code that
    // never sent left no trace anywhere. Never throws.
    await observeLoginCodeSend(username, person.email, sendResult);
    if (sendResult.success) {
      await issueCode(username, code);
    } else if (!bypassActive) {
      await blockForUndeliverableCode(username, person, sendResult.message, "login.blocked_code_undeliverable");
      return res.status(403).json({ error: "Unable to send your login code right now. Contact your administrator." });
    }
    // else: the email failed to send, but an active bypass code covers
    // it — fall through without a real emailed code.
  }

  return res.json({ pendingTwoFactor: true, loginToken: signPendingTwoFactorToken(username, person!.id) });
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
  // Owner request, 2026-12-07 — a correct password also clears the
  // rate limiter's failed-attempt counter for this account, so a few
  // mistypes followed by a success do not linger for the rest of the
  // 15-minute window. Several staff share one desk login, which makes
  // that sequence ordinary rather than suspicious.
  resetLoginRateLimitForUsername(username);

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

  // Multi-person accounts — a shared login like "md" covers several real
  // people. More than one and we don't yet know who's actually typing:
  // ask ("Who are you?") before deciding anything about a login code.
  // Exactly one (or zero) resolves automatically, same single round trip
  // this endpoint always did.
  const people = user.people ?? [];
  if (people.length > 1) {
    return res.json({
      chooseIdentity: true,
      accountToken: signIdentityPendingToken(username),
      // Never the emails — people sharing a login shouldn't see each
      // other's addresses. `available` drives the frontend's greyed-out
      // state (server still enforces the same block if picked anyway).
      //
      // Urgent fix, 2026-12-03: this used to be `canReceiveLoginCode(p.email)`
      // alone — the SEND allowlist (who may ever receive an emailed code),
      // not whether a code is even required. With LOGIN_EMAIL_CODE_MODE
      // off (the real setting today) nobody needs a code at all, but every
      // person not on the allowlist still greyed out — only Priyanshu
      // (the one allowlisted address) could ever pick himself on any
      // desk. The allowlist must only gate deliverability of a code that's
      // actually going to be sent, never login itself.
      people: people.map((p) => ({
        id: p.id,
        name: p.name,
        available: !personNeedsLoginCode(req, username, p) || canReceiveLoginCode(p.email),
      })),
    });
  }

  return proceedWithPerson(req, res, user, username, resolveAutoPerson(username));
});

const choosePersonSchema = z.object({ accountToken: z.string().min(1), personId: z.string().min(1) });

router.post("/choose-person", validate(choosePersonSchema), async (req, res) => {
  const { accountToken, personId } = req.body as z.infer<typeof choosePersonSchema>;
  let username: string;
  try {
    ({ username } = verifyIdentityPendingToken(accountToken));
  } catch {
    return res.status(401).json({ error: "Login session expired — please log in again." });
  }

  const user = getUser(username);
  if (!user) return res.status(401).json({ error: "Unknown user" });
  const person = user.people?.find((p) => p.id === personId);
  if (!person) return res.status(400).json({ error: "Invalid selection — please log in again." });

  return proceedWithPerson(req, res, user, username, person);
});

const verifyCodeSchema = z.object({ loginToken: z.string().min(1), code: z.string().min(1) });

router.post("/verify-code", validate(verifyCodeSchema), async (req, res) => {
  const { loginToken, code } = req.body as z.infer<typeof verifyCodeSchema>;
  let username: string;
  let personId: string | undefined;
  try {
    ({ username, personId } = verifyPendingTwoFactorToken(loginToken));
  } catch {
    return res.status(401).json({ error: "Login session expired — please log in again." });
  }

  const user = getUser(username);
  if (!user) return res.status(401).json({ error: "Unknown user" });

  // Admin-issued one-time login bypass (server/src/auth/loginBypass.ts) —
  // checked first, ahead of md's own recovery codes, as another
  // alternative to the emailed OTP. Single-use: a correct match consumes
  // it immediately. Scoped to the specific person this loginToken
  // already carries — never usable for a different person on the same
  // shared login.
  if (personId && (await consumeBypassCode(username, personId, code))) {
    clearCode(username); // the pending emailed OTP, if any, is moot now
  } else if (user.role === "md" && looksLikeRecoveryCode(code)) {
    // md backup recovery codes — an alternative to the emailed OTP, never
    // the other way around (a non-md submitting a recovery-code-shaped
    // value just falls through to the normal "Incorrect code" path below).
    // The person was already chosen before this step (loginToken carries
    // it regardless of which verifier completes the flow).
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

  const displayName = resolveDisplayName(user, personId);

  if (env.loginEmailCodeMode === "new_device" && personId) {
    const deviceToken = issueDeviceTrust(username, personId, req.headers["user-agent"]?.toString().slice(0, 200) ?? "Unknown device");
    res.cookie(DEVICE_COOKIE, deviceToken, deviceCookieOpts);
  }

  recordLogin(username, user.role, displayName, "success");
  return res.json(issueSession(res, username, user.role, displayName, user.tokenVersion ?? 0, personId));
});

const resendCodeSchema = z.object({ loginToken: z.string().min(1) });

router.post("/resend-code", validate(resendCodeSchema), async (req, res) => {
  const { loginToken } = req.body as z.infer<typeof resendCodeSchema>;
  let username: string;
  let personId: string | undefined;
  try {
    ({ username, personId } = verifyPendingTwoFactorToken(loginToken));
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
  const person = personId ? user?.people?.find((p) => p.id === personId) : undefined;
  if (!user || !person?.email) {
    return res.status(403).json({ error: "No email is on file for this person. Contact your administrator." });
  }

  const code = generateCode();
  const sendResult = await sendLoginCode(person.email, code);
  // INCIDENT FIX, 2026-12-07 — same observability on the resend path.
  await observeLoginCodeSend(username, person.email, sendResult);
  if (!sendResult.success) {
    await blockForUndeliverableCode(username, person, sendResult.message, "login.blocked_code_undeliverable");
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

  // No person context at this point — a legacy forced-reset happens
  // before any "Who are you?" step. Falls back to the account's own name.
  recordLogin(username, updated.role, updated.name, "success");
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
    const { username, tokenVersion, lastActivityAt, personId } = verifyRefreshToken(token);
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
    // Multi-person accounts — re-resolve the CURRENT person name fresh on
    // every refresh (not whatever was baked into the access token 15
    // minutes ago), so an md rename takes effect on this person's very
    // next refresh rather than waiting for a full re-login.
    const displayName = resolveDisplayName(user, personId);
    const accessToken = signAccessToken({ username, role: user.role, name: displayName, tokenVersion: user.tokenVersion ?? 0, personId });
    // Rotate the refresh token (fresh lastActivityAt) and the CSRF token
    // together on every successful refresh — same "touch on use" idea
    // trustedDevices.ts's lastUsedAt already applies to devices.
    res.cookie(REFRESH_COOKIE, signRefreshToken(username, tokenVersion, Date.now(), personId), cookieOpts);
    res.cookie(CSRF_COOKIE, generateCsrfToken(), csrfCookieOpts);
    return res.json({ accessToken, user: { username, role: user.role, name: displayName } });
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
  await recordAudit(req.user!.name, "user.recovery_codes_generated", { target_username: username });
  res.json({ codes });
});

export default router;

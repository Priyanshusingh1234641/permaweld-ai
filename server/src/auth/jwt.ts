import jwt from "jsonwebtoken";
import { env } from "../config/env";

export interface AccessClaims {
  username: string;
  role: string;
  name: string;
  // RBAC audit fix (2026-11-19, Fix 3) — the user's CURRENT
  // UserRecord.tokenVersion at the moment this token was minted (same
  // field refresh tokens already carry — see signRefreshToken() below).
  // middleware/auth.ts's requireAuth compares this against the user's
  // live tokenVersion on every request, closing the gap the pre-existing
  // /refresh-only check left open (a stolen/still-valid access token
  // kept working for its full 15-minute life even after a password
  // reset revoked the session). Optional so a token minted before this
  // fix (or by a test's own signAccessToken({username,role,name}) call
  // with no tokenVersion) is treated as a legacy token and skips this
  // specific check — it still expires naturally within 15 minutes, the
  // same accepted trade-off the /refresh check already documented.
  tokenVersion?: number;
  // Multi-person accounts — which PERSON (auth/users.ts's PersonRecord)
  // on this shared login is actually logged in. `name` above already
  // carries that person's own display name (routes/auth.routes.ts
  // resolves it once per sign); `personId` is kept too so /refresh can
  // re-resolve the CURRENT name if md renames the person later, and so
  // per-person trusted-device checks have something to key on. Absent
  // for a 0-person account or the legacy forced-reset path.
  personId?: string;
}

export function signAccessToken(claims: AccessClaims): string {
  return jwt.sign(claims, env.jwtSecret, { expiresIn: "15m" });
}

export function verifyAccessToken(token: string): AccessClaims {
  return jwt.verify(token, env.jwtSecret) as AccessClaims;
}

// tokenVersion is the user's CURRENT UserRecord.tokenVersion at the
// moment this token is minted — see auth/users.ts's resetUserPassword()
// and routes/auth.routes.ts's /refresh for the invalidation check this
// exists for. Defaults to 0 for any caller that omits it (none should,
// but a stateless JWT system has no way to force the argument).
//
// lastActivityAt (epoch ms, defaults to "now") backs idle logout: /refresh
// re-signs this token with a fresh lastActivityAt on every successful
// call and rejects once too much real time has passed since the
// PREVIOUS one — see routes/auth.routes.ts's /refresh. Real enforcement
// is the frontend's own activity-tracked timer (next-app/hooks/
// use-idle-logout.ts); this is defense-in-depth, not a perfect backstop
// (a background API call also counts as "activity" here).
// personId travels with the refresh token too (not personName — that's
// always re-resolved fresh from the CURRENT PersonRecord at sign time, so
// a renamed person shows their new name on their very next /refresh
// rather than carrying a stale one for up to 7 days).
export function signRefreshToken(username: string, tokenVersion: number = 0, lastActivityAt: number = Date.now(), personId?: string): string {
  return jwt.sign({ username, tokenVersion, lastActivityAt, personId }, env.jwtRefreshSecret, { expiresIn: "7d" });
}

export function verifyRefreshToken(token: string): { username: string; tokenVersion: number; lastActivityAt: number; personId?: string } {
  const claims = jwt.verify(token, env.jwtRefreshSecret) as { username: string; tokenVersion?: number; lastActivityAt?: number; personId?: string };
  // No lastActivityAt at all means a token minted before this fix — treat
  // it as "just active" rather than instantly expiring every pre-existing
  // session the moment this ships.
  return { username: claims.username, tokenVersion: claims.tokenVersion ?? 0, lastActivityAt: claims.lastActivityAt ?? Date.now(), personId: claims.personId };
}

// Email-code login verification — a password was already confirmed
// correct, but the second factor hasn't been entered yet. `personId` is
// set once a person is known (either auto-resolved as the account's only
// person, or chosen via /choose-person below) — issueSession() is only
// ever called after /verify-code succeeds, never before.
export function signPendingTwoFactorToken(username: string, personId?: string): string {
  return jwt.sign({ username, personId, purpose: "2fa_pending" }, env.jwtSecret, { expiresIn: "10m" });
}

export function verifyPendingTwoFactorToken(token: string): { username: string; personId?: string } {
  const claims = jwt.verify(token, env.jwtSecret) as { username: string; personId?: string; purpose: string };
  if (claims.purpose !== "2fa_pending") throw new Error("Invalid pending-2FA token");
  return { username: claims.username, personId: claims.personId };
}

// Multi-person accounts — password just confirmed correct, but the
// account has more than one person and none has been chosen yet
// ("Who are you?"). Carries no role/name/tokenVersion, same minimal-
// claims posture as signPendingTwoFactorToken above; routes/auth.routes.ts's
// /choose-person is the only consumer.
export function signIdentityPendingToken(username: string): string {
  return jwt.sign({ username, purpose: "identity_pending" }, env.jwtSecret, { expiresIn: "10m" });
}

export function verifyIdentityPendingToken(token: string): { username: string } {
  const claims = jwt.verify(token, env.jwtSecret) as { username: string; purpose: string };
  if (claims.purpose !== "identity_pending") throw new Error("Invalid identity-pending token");
  return { username: claims.username };
}

// Trusted device (LOGIN_EMAIL_CODE_MODE=new_device) — per PERSON, not per
// account (a shared login's people each get their own trust). The raw
// token lives in an httpOnly cookie; auth/trustedDevices.ts additionally
// checks the id+hash pair against that specific person's own record so a
// single device can be revoked (by md, or by resetUserPassword()/
// setUserActive(false)) without waiting for the full 30-day expiry, the
// same server-side-revocation pattern tokenVersion already uses for
// sessions.
export function signDeviceToken(username: string, personId: string, deviceId: string): string {
  return jwt.sign({ username, personId, deviceId, purpose: "trusted_device" }, env.jwtSecret, { expiresIn: "30d" });
}

export function verifyDeviceToken(token: string): { username: string; personId: string; deviceId: string } {
  const claims = jwt.verify(token, env.jwtSecret) as { username: string; personId: string; deviceId: string; purpose: string };
  if (claims.purpose !== "trusted_device") throw new Error("Invalid device token");
  return { username: claims.username, personId: claims.personId, deviceId: claims.deviceId };
}

export function signResetToken(username: string): string {
  // Short-lived token proving the user just authenticated with their legacy
  // password — only usable to set a new bcrypt password, not as a session.
  return jwt.sign({ username, purpose: "password_reset" }, env.jwtSecret, { expiresIn: "10m" });
}

export function verifyResetToken(token: string): { username: string } {
  const claims = jwt.verify(token, env.jwtSecret) as { username: string; purpose: string };
  if (claims.purpose !== "password_reset") throw new Error("Invalid reset token");
  return { username: claims.username };
}

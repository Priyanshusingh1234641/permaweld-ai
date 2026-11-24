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
export function signRefreshToken(username: string, tokenVersion: number = 0, lastActivityAt: number = Date.now()): string {
  return jwt.sign({ username, tokenVersion, lastActivityAt }, env.jwtRefreshSecret, { expiresIn: "7d" });
}

export function verifyRefreshToken(token: string): { username: string; tokenVersion: number; lastActivityAt: number } {
  const claims = jwt.verify(token, env.jwtRefreshSecret) as { username: string; tokenVersion?: number; lastActivityAt?: number };
  // No lastActivityAt at all means a token minted before this fix — treat
  // it as "just active" rather than instantly expiring every pre-existing
  // session the moment this ships.
  return { username: claims.username, tokenVersion: claims.tokenVersion ?? 0, lastActivityAt: claims.lastActivityAt ?? Date.now() };
}

// Email-code login verification — a password was already confirmed
// correct, but the second factor hasn't been entered yet. Carries no
// session claims (role/name/tokenVersion) at all — issueSession() is only
// ever called after /verify-code succeeds, never before.
export function signPendingTwoFactorToken(username: string): string {
  return jwt.sign({ username, purpose: "2fa_pending" }, env.jwtSecret, { expiresIn: "10m" });
}

export function verifyPendingTwoFactorToken(token: string): { username: string } {
  const claims = jwt.verify(token, env.jwtSecret) as { username: string; purpose: string };
  if (claims.purpose !== "2fa_pending") throw new Error("Invalid pending-2FA token");
  return { username: claims.username };
}

// Trusted device (LOGIN_EMAIL_CODE_MODE=new_device) — the raw token lives
// in an httpOnly cookie; auth/trustedDevices.ts additionally checks the
// id+hash pair against the user's own record so a single device can be
// revoked (by md, or by resetUserPassword()/setUserActive(false)) without
// waiting for the full 30-day expiry, the same server-side-revocation
// pattern tokenVersion already uses for sessions.
export function signDeviceToken(username: string, deviceId: string): string {
  return jwt.sign({ username, deviceId, purpose: "trusted_device" }, env.jwtSecret, { expiresIn: "30d" });
}

export function verifyDeviceToken(token: string): { username: string; deviceId: string } {
  const claims = jwt.verify(token, env.jwtSecret) as { username: string; deviceId: string; purpose: string };
  if (claims.purpose !== "trusted_device") throw new Error("Invalid device token");
  return { username: claims.username, deviceId: claims.deviceId };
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

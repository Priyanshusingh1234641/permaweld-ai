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
export function signRefreshToken(username: string, tokenVersion: number = 0): string {
  return jwt.sign({ username, tokenVersion }, env.jwtRefreshSecret, { expiresIn: "7d" });
}

export function verifyRefreshToken(token: string): { username: string; tokenVersion: number } {
  const claims = jwt.verify(token, env.jwtRefreshSecret) as { username: string; tokenVersion?: number };
  return { username: claims.username, tokenVersion: claims.tokenVersion ?? 0 };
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

import jwt from "jsonwebtoken";
import { env } from "../config/env";

export interface AccessClaims {
  username: string;
  role: string;
  name: string;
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

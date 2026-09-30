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

export function signRefreshToken(username: string): string {
  return jwt.sign({ username }, env.jwtRefreshSecret, { expiresIn: "7d" });
}

export function verifyRefreshToken(token: string): { username: string } {
  return jwt.verify(token, env.jwtRefreshSecret) as { username: string };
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

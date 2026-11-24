import crypto from "crypto";
import { NextFunction, Request, Response } from "express";
import { env } from "../config/env";

// Double-submit cookie CSRF protection — only needed for the two routes
// authenticated SOLELY by a cookie a browser attaches automatically
// (/auth/refresh, /auth/logout). Every other mutating route requires the
// Authorization: Bearer header instead, which a cross-site page cannot
// forge, so it needs no CSRF check of its own.
export const CSRF_COOKIE = "csrf_token";

export const csrfCookieOpts = {
  httpOnly: false, // the frontend must be able to read this to echo it back as a header
  secure: env.isProd,
  sameSite: "strict" as const,
  maxAge: 7 * 24 * 60 * 60 * 1000, // matches the refresh-token cookie's own lifetime
};

export function generateCsrfToken(): string {
  return crypto.randomBytes(32).toString("hex");
}

export function requireCsrf(req: Request, res: Response, next: NextFunction) {
  const cookieToken = req.cookies?.[CSRF_COOKIE];
  const headerToken = req.headers["x-csrf-token"];
  if (!cookieToken || !headerToken || cookieToken !== headerToken) {
    return res.status(403).json({ error: "Invalid or missing CSRF token" });
  }
  next();
}

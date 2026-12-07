// INCIDENT FIX, 2026-12-07 — staff login OTPs silently never arrived.
//
// Every browser request reaches this app through two proxies
// (cloudflared -> Next.js's /api/* rewrite -> Express), so the socket
// peer is always 127.0.0.1 and `req.ip` was identical for every member
// of staff. The login limiter therefore shared ONE bucket across the
// whole company: 5 attempts per 15 minutes for everyone combined. A 429
// short-circuits before the route handler, so no code was generated, no
// email was attempted, and login_history.json recorded nothing — the
// person just saw a generic error and no OTP ever arrived.
//
// express-rate-limit had been reporting the underlying misconfiguration
// itself since 2026-12-02, the day the tunnel went up:
// ERR_ERL_UNEXPECTED_X_FORWARDED_FOR, 54 times into express_task.log.
//
// These live in their own module rather than inline in app.ts so the
// real, production middleware can be exercised directly by a test
// without 60 full HTTP round-trips through the whole application (which
// measurably starved the shared test worker pool and made unrelated
// suites time out).
import rateLimit from "express-rate-limit";
import type { Request } from "express";

export const LOGIN_WINDOW_MS = 15 * 60 * 1000;

/**
 * FAILED attempts per account, per window. The limit is about stopping
 * someone guessing at ONE account, which is what this key expresses.
 *
 * Raised from 5 to 10 on 2026-12-07 (owner request): several staff
 * share one desk login, so a handful of genuine mistyped passwords
 * across different people on the same account is ordinary, not an
 * attack. Only failures count (`skipSuccessfulRequests` below) and a
 * correct password clears the counter outright
 * (resetLoginRateLimitForUsername), so ten is ten real wrong guesses
 * in a row — not ten sign-ins.
 */
export const LOGIN_MAX_PER_USERNAME = 10;

/** Per source address — deliberately ~10x looser. This exists only for
 *  the case a username key cannot cover: a script spraying one attempt
 *  each at many different accounts. Normal staff use never reaches it,
 *  including several people behind one office NAT address. */
export const LOGIN_MAX_PER_IP = 50;

const TOO_MANY = { error: "Too many login attempts, try again later" };

/**
 * The username a login attempt is for, normalised. Keying on this
 * rather than the IP is both safer and more accurate:
 *
 *   * it cannot be abused to lock someone else out — a request carrying
 *     Mani's username can only ever exhaust Mani's own budget;
 *   * it survives the whole office sharing one NAT address, which an IP
 *     key does not, even with `trust proxy` set correctly.
 *
 * Falls back to the IP when the body carries no usable username (a
 * malformed request), so such requests still get a real key instead of
 * all collapsing into one shared bucket.
 */
export function loginRateLimitKey(req: Request): string {
  const raw = (req.body as { username?: unknown } | undefined)?.username;
  const username = typeof raw === "string" ? raw.trim().toLowerCase() : "";
  return username ? `u:${username}` : `ip:${req.ip ?? "unknown"}`;
}

/**
 * Build the pair of limiters. The limits are parameters purely so a
 * test can exercise this exact code with small numbers — proving a
 * spray is refused needs one request past the ceiling, and at the real
 * ceiling of 50 that is enough HTTP round-trips to measurably slow the
 * shared test worker pool. Production always uses the defaults.
 */
export function createLoginLimiters(
  maxPerUsername: number = LOGIN_MAX_PER_USERNAME,
  maxPerIp: number = LOGIN_MAX_PER_IP
) {
  return {
    byUsername: rateLimit({
      windowMs: LOGIN_WINDOW_MS,
      limit: maxPerUsername,
      message: TOO_MANY,
      keyGenerator: loginRateLimitKey,
      // Only FAILED attempts count (owner request, 2026-12-07). A 2xx
      // response — a correct password, whether it goes straight to a
      // session or on to the OTP step — is not counted at all, so a
      // shared desk login signing in repeatedly can never exhaust its
      // own budget. A correct password additionally CLEARS the counter
      // outright; see resetLoginRateLimitForUsername below.
      skipSuccessfulRequests: true,
      // This limiter does not key on req.ip, so the library's proxy
      // validation is not meaningful here and would only re-raise the
      // noisy startup warning the `trust proxy` fix in app.ts addresses.
      validate: { xForwardedForHeader: false },
    }),
    byIp: rateLimit({
      windowMs: LOGIN_WINDOW_MS,
      limit: maxPerIp,
      message: TOO_MANY,
    }),
  };
}

const production = createLoginLimiters();
export const loginLimiterByUsername = production.byUsername;
export const loginLimiterByIp = production.byIp;

/**
 * Clear an account's failed-attempt counter. Called the moment a
 * password is confirmed correct (routes/auth.routes.ts, beside
 * clearFailedPassword), so someone who mistypes a few times and then
 * gets it right starts clean again rather than carrying those failures
 * for the rest of the 15-minute window.
 *
 * `skipSuccessfulRequests` alone would only stop the successful attempt
 * being counted; it would leave the earlier failures in place. Both
 * together give the behaviour the owner asked for: only failures count,
 * and a successful login resets the counter.
 *
 * Never throws — a limiter bookkeeping problem must not be able to fail
 * a login that has already been authenticated.
 */
export function resetLoginRateLimitForUsername(username: string): void {
  const normalised = username.trim().toLowerCase();
  if (!normalised) return;
  try {
    loginLimiterByUsername.resetKey(`u:${normalised}`);
  } catch {
    // MemoryStore always supports resetKey; a future shared store might
    // not. Degrading to "the counter simply expires on its own" is
    // correct behaviour, not an error worth surfacing to the user.
  }
}

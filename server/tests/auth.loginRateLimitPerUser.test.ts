// INCIDENT, 2026-12-07 — staff login OTP emails "not arriving".
//
// Root cause: every request reaches this app through two proxies
// (cloudflared -> Next.js /api rewrite -> Express), `trust proxy` was
// never set, so req.ip was 127.0.0.1 for EVERY member of staff and the
// login limiter was ONE company-wide bucket of 5 attempts per 15
// minutes. A 429 short-circuits before the route handler, so no code is
// generated, no email is attempted, and login_history.json records
// nothing — the person sees no OTP and leaves no trace anywhere.
//
// These exercise the REAL production middleware
// (src/middleware/loginRateLimit.ts), mounted on a bare express app so
// the suite stays fast. A previous version drove this through the whole
// application and its 60 round-trips measurably starved the shared
// vitest worker pool, timing out unrelated files.
import { beforeEach, describe, expect, it, vi } from "vitest";
import express from "express";
import request from "supertest";

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: vi.fn().mockResolvedValue({}), post: vi.fn().mockResolvedValue({}), getBinary: vi.fn(), postBinary: vi.fn(), delete: vi.fn() },
}));

const ORIGINAL_ENV = { ...process.env };

beforeEach(() => {
  vi.resetModules();
  process.env = { ...ORIGINAL_ENV };
});

/** A bare app carrying only the real limiters, so a 200 means "the
 *  limiter let it through" and nothing else can colour the result. */
async function limiterApp(maxPerUsername?: number, maxPerIp?: number) {
  const { createLoginLimiters } = await import("../src/middleware/loginRateLimit");
  const { byUsername, byIp } = createLoginLimiters(maxPerUsername, maxPerIp);
  const app = express();
  app.set("trust proxy", "loopback");
  app.use(express.json());
  app.post("/api/auth/login", byUsername, byIp, (_req, res) => {
    res.json({ reached: true });
  });
  return app;
}

function attempt(app: express.Express, username?: string) {
  const body = username === undefined ? { password: "x" } : { username, password: "x" };
  return request(app).post("/api/auth/login").send(body);
}

describe("Login rate limiting is per-username, not one shared bucket", () => {
  it("does not let one user's attempts lock out a different user", async () => {
    const app = await limiterApp();

    // Burn Mani's entire budget (5 per 15 min).
    for (let i = 0; i < 5; i++) {
      expect((await attempt(app, "mani")).status).toBe(200);
    }
    // The 6th for the SAME username is correctly refused.
    expect((await attempt(app, "mani")).status).toBe(429);

    // A DIFFERENT user must be completely unaffected. Before the fix
    // this returned 429, and that was the whole incident: one person's
    // attempts silently consumed everyone else's login budget.
    expect((await attempt(app, "priyanshu")).status).toBe(200);
  });

  it("treats the same username case-insensitively, so casing cannot multiply the budget", async () => {
    const app = await limiterApp();
    for (let i = 0; i < 5; i++) await attempt(app, "mani");
    expect((await attempt(app, "  MANI  ")).status).toBe(429);
  });

  it("still refuses a sustained spray of many different usernames from one source", async () => {
    // The backstop a username key cannot provide: one attempt each
    // against many DIFFERENT accounts, so the username key never
    // repeats and only the per-IP ceiling can stop it. Small limits
    // here (production is 5 / 50) exercise the same code cheaply.
    const app = await limiterApp(5, 6);
    for (let i = 0; i < 6; i++) {
      expect((await attempt(app, `sprayed-${i}`)).status).toBe(200);
    }
    expect((await attempt(app, "sprayed-last")).status).toBe(429);
  });

  it("lets normal staff traffic through — the per-IP backstop is far above real use", async () => {
    // Production numbers, exercised as a ratio rather than by firing 50
    // requests: eight people at the full per-account limit each is 40
    // attempts, still under the 50 per-IP ceiling they all share.
    const m = await import("../src/middleware/loginRateLimit");
    const STAFF = 8;
    expect(STAFF * m.LOGIN_MAX_PER_USERNAME).toBeLessThanOrEqual(m.LOGIN_MAX_PER_IP);
  });

  it("falls back to an IP key rather than one shared bucket when the body has no username", async () => {
    const app = await limiterApp();
    expect((await attempt(app)).status).toBe(200);
  });
});

describe("The key function itself", () => {
  it("keys on the username when one is present", async () => {
    const { loginRateLimitKey } = await import("../src/middleware/loginRateLimit");
    expect(loginRateLimitKey({ body: { username: " Mani " }, ip: "1.2.3.4" } as never)).toBe("u:mani");
  });

  it("keys on the IP only when there is no usable username", async () => {
    const { loginRateLimitKey } = await import("../src/middleware/loginRateLimit");
    expect(loginRateLimitKey({ body: {}, ip: "1.2.3.4" } as never)).toBe("ip:1.2.3.4");
    expect(loginRateLimitKey({ body: { username: 42 }, ip: "1.2.3.4" } as never)).toBe("ip:1.2.3.4");
  });

  it("keeps the per-account limit well below the per-IP backstop", async () => {
    const m = await import("../src/middleware/loginRateLimit");
    expect(m.LOGIN_MAX_PER_USERNAME).toBeLessThan(m.LOGIN_MAX_PER_IP);
  });
});

// The two `trust proxy` assertions that complete this fix live in
// tests/app.securityHeaders.test.ts, beside the other app-level
// settings — they need the whole app booted, and this file deliberately
// boots nothing heavier than a bare express instance.

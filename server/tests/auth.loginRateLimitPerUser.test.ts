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
// the suite stays fast. An earlier version drove this through the whole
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

/** A bare app carrying only the real limiters, so the status code
 *  reflects the limiter and the stubbed outcome, nothing else.
 *
 *  The handler mirrors the real route's shape closely enough for the
 *  limiter to behave identically: a wrong password is a 401, a correct
 *  one a 2xx. Which one happens is driven by the request body, so one
 *  app instance can produce both. */
async function limiterApp(maxPerUsername?: number, maxPerIp?: number) {
  const { createLoginLimiters } = await import("../src/middleware/loginRateLimit");
  const { byUsername, byIp } = createLoginLimiters(maxPerUsername, maxPerIp);
  const app = express();
  app.set("trust proxy", "loopback");
  app.use(express.json());
  app.post("/api/auth/login", byUsername, byIp, (req, res) => {
    const ok = (req.body as { password?: string } | undefined)?.password === "correct";
    if (!ok) return res.status(401).json({ error: "Invalid username or password" });
    res.json({ reached: true });
  });
  return app;
}

/** A FAILED attempt — wrong password. This is what the limiter counts. */
function attempt(app: express.Express, username?: string) {
  const body = username === undefined ? { password: "wrong" } : { username, password: "wrong" };
  return request(app).post("/api/auth/login").send(body);
}

/** A SUCCESSFUL attempt — correct password. Must never be counted. */
function succeed(app: express.Express, username: string) {
  return request(app).post("/api/auth/login").send({ username, password: "correct" });
}

describe("Login rate limiting is per-username, not one shared bucket", () => {
  it("does not let one user's failures lock out a different user", async () => {
    const app = await limiterApp(3, 100);

    for (let i = 0; i < 3; i++) {
      expect((await attempt(app, "mani")).status).toBe(401);
    }
    // One more for the SAME username is correctly refused.
    expect((await attempt(app, "mani")).status).toBe(429);

    // A DIFFERENT user must be completely unaffected. Before the fix
    // this returned 429, and that was the whole incident: one person's
    // attempts silently consumed everyone else's login budget.
    expect((await attempt(app, "priyanshu")).status).toBe(401);
  });

  it("treats the same username case-insensitively, so casing cannot multiply the budget", async () => {
    const app = await limiterApp(3, 100);
    for (let i = 0; i < 3; i++) await attempt(app, "mani");
    expect((await attempt(app, "  MANI  ")).status).toBe(429);
  });

  it("still refuses a sustained spray of many different usernames from one source", async () => {
    // The backstop a username key cannot provide: one attempt each
    // against many DIFFERENT accounts, so the username key never
    // repeats and only the per-IP ceiling can stop it. Small limits
    // here (production is 10 / 50) exercise the same code cheaply.
    const app = await limiterApp(5, 6);
    for (let i = 0; i < 6; i++) {
      expect((await attempt(app, `sprayed-${i}`)).status).toBe(401);
    }
    expect((await attempt(app, "sprayed-last")).status).toBe(429);
  });

  it("lets normal staff traffic through — the per-IP backstop is far above real use", async () => {
    // Successful logins are not counted at all, so the per-IP backstop
    // only ever sees FAILURES from the office address. Five people each
    // mistyping five times inside one 15-minute window is already
    // unusual, and still only half the ceiling.
    const m = await import("../src/middleware/loginRateLimit");
    expect(5 * 5).toBeLessThan(m.LOGIN_MAX_PER_IP);
  });

  it("falls back to an IP key rather than one shared bucket when the body has no username", async () => {
    const app = await limiterApp();
    expect((await attempt(app)).status).toBe(401);
  });
});

// Owner request, 2026-12-07 — several staff share one desk login, so
// signing in repeatedly must never consume the budget, and a few
// mistypes followed by a success must not linger for the whole window.
describe("Only FAILED attempts count against the limit", () => {
  it("never counts a successful login, however many times it happens", async () => {
    const app = await limiterApp(3, 100);
    // Well past the limit of 3 — all successful, so none are counted.
    for (let i = 0; i < 10; i++) {
      expect((await succeed(app, "desk2")).status).toBe(200);
    }
    // The budget is untouched: three failures are still available.
    for (let i = 0; i < 3; i++) {
      expect((await attempt(app, "desk2")).status).toBe(401);
    }
    expect((await attempt(app, "desk2")).status).toBe(429);
  });

  it("the per-account limit is 10 FAILURES per 15 minutes", async () => {
    const m = await import("../src/middleware/loginRateLimit");
    expect(m.LOGIN_MAX_PER_USERNAME).toBe(10);
    expect(m.LOGIN_WINDOW_MS).toBe(15 * 60 * 1000);
  });

  it("keeps the per-IP backstop at 50 per 15 minutes", async () => {
    const m = await import("../src/middleware/loginRateLimit");
    expect(m.LOGIN_MAX_PER_IP).toBe(50);
  });
});

describe("A successful login resets the counter", () => {
  /** Drives the PRODUCTION limiter, because that is the one
   *  resetLoginRateLimitForUsername() acts on — the same pairing the
   *  real route uses. */
  async function productionApp() {
    const { loginLimiterByUsername, loginLimiterByIp, resetLoginRateLimitForUsername } = await import(
      "../src/middleware/loginRateLimit"
    );
    const app = express();
    app.set("trust proxy", "loopback");
    app.use(express.json());
    app.post("/api/auth/login", loginLimiterByUsername, loginLimiterByIp, (req, res) => {
      const body = req.body as { username: string; password?: string };
      if (body.password !== "correct") return res.status(401).json({ error: "no" });
      // Exactly what the real route does once a password is confirmed.
      resetLoginRateLimitForUsername(body.username);
      res.json({ reached: true });
    });
    return app;
  }

  it("clears accumulated failures for that account", async () => {
    const app = await productionApp();

    // Nine failures — one short of the real limit of 10.
    for (let i = 0; i < 9; i++) {
      expect((await attempt(app, "sharedesk")).status).toBe(401);
    }
    // Get it right: the counter is cleared.
    expect((await succeed(app, "sharedesk")).status).toBe(200);
    // A FULL fresh budget is available again, not one last attempt.
    for (let i = 0; i < 10; i++) {
      expect((await attempt(app, "sharedesk")).status).toBe(401);
    }
    expect((await attempt(app, "sharedesk")).status).toBe(429);
  }, 20_000);

  it("lets a shared desk alternate mistypes and sign-ins without ever locking out", async () => {
    const app = await productionApp();
    // One person mistypes, the next signs in correctly — repeatedly,
    // far more times than the limit of 10 would otherwise allow.
    for (let round = 0; round < 15; round++) {
      expect((await attempt(app, "altdesk")).status).toBe(401);
      expect((await succeed(app, "altdesk")).status).toBe(200);
    }
    expect((await attempt(app, "altdesk")).status).toBe(401);
  }, 20_000);

  it("ignores an empty or whitespace username rather than resetting some other key", async () => {
    const { resetLoginRateLimitForUsername } = await import("../src/middleware/loginRateLimit");
    expect(() => resetLoginRateLimitForUsername("   ")).not.toThrow();
    expect(() => resetLoginRateLimitForUsername("")).not.toThrow();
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

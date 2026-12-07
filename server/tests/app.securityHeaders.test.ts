import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import request from "supertest";

// app.ts's helmet() call (default-src 'self' CSP, prod-gated HSTS) — end
// to end through /health, a route needing no auth and no pyClient.

const ORIGINAL_ENV = { ...process.env };

beforeEach(() => {
  vi.resetModules();
  process.env = { ...ORIGINAL_ENV };
});

afterEach(() => {
  process.env = { ...ORIGINAL_ENV };
});

describe("security headers (helmet)", () => {
  it("sets a default-src 'self' Content-Security-Policy", async () => {
    const { default: app } = await import("../src/app");
    const res = await request(app).get("/health");

    expect(res.headers["content-security-policy"]).toContain("default-src 'self'");
  });

  it("includes frame-ancestors 'none' and object-src 'none'", async () => {
    const { default: app } = await import("../src/app");
    const res = await request(app).get("/health");

    expect(res.headers["content-security-policy"]).toContain("frame-ancestors 'none'");
    expect(res.headers["content-security-policy"]).toContain("object-src 'none'");
  });

  it("does NOT send Strict-Transport-Security in development (no TLS locally)", async () => {
    process.env.NODE_ENV = "development";
    const { default: app } = await import("../src/app");
    const res = await request(app).get("/health");

    expect(res.headers["strict-transport-security"]).toBeUndefined();
  });

  it("sends Strict-Transport-Security in production", async () => {
    process.env.NODE_ENV = "production";
    process.env.CORS_ALLOWED_ORIGINS = "https://app.example.com";
    const { default: app } = await import("../src/app");
    const res = await request(app).get("/health");

    expect(res.headers["strict-transport-security"]).toContain("max-age=");
  });

  it("still sets helmet's other standard protections (X-Content-Type-Options)", async () => {
    const { default: app } = await import("../src/app");
    const res = await request(app).get("/health");

    expect(res.headers["x-content-type-options"]).toBe("nosniff");
  });

  // INCIDENT FIX, 2026-12-07 — these two live here, beside the other
  // app-level settings, rather than in the login rate-limit suite: they
  // need the whole app booted, and importing src/app is expensive
  // enough that adding two more boots to the run measurably starved the
  // parallel worker pool and timed out unrelated files.
  it("trusts the loopback proxy hop, so req.ip is the real client again", async () => {
    const { default: app } = await import("../src/app");
    // Before this, `trust proxy` was false (the Express default). With
    // cloudflared -> Next.js /api rewrite -> here, that made req.ip
    // 127.0.0.1 for EVERY member of staff, so both rate limiters shared
    // one company-wide bucket — the cause of the "OTP never arrived"
    // incident. express-rate-limit had been warning about it since
    // 2026-12-02 (ERR_ERL_UNEXPECTED_X_FORWARDED_FOR, 54 times).
    expect(app.get("trust proxy")).toBe("loopback");
  });

  it("does not trust an arbitrary proxy — an X-Forwarded-For from the open tunnel must not be blindly believed", async () => {
    const { default: app } = await import("../src/app");
    // `true` would trust the leftmost X-Forwarded-For from anyone who
    // can reach the public tunnel, letting a caller forge their source
    // address and evade the per-IP backstop entirely.
    expect(app.get("trust proxy")).not.toBe(true);
  });
});

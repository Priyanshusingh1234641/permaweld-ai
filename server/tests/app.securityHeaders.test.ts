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
});

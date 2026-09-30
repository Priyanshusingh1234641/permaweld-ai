import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import request from "supertest";

// Phase 14, Part 2 — CORS integration tests through the REAL app, not just
// checking the resolved config value (Phase 13's config.env.test.ts already
// covers that). This confirms the `cors` middleware actually behaves as
// configured when a real request arrives — allowed origin, denied
// production origin, and dev-safe fallback — end to end.
//
// env.corsAllowedOrigins is resolved once at app.ts's module-load time, so
// each case resets modules and re-imports with a fresh process.env.

vi.mock("../src/services/pyClient", () => ({
  pyClient: { get: vi.fn().mockResolvedValue({}), post: vi.fn().mockResolvedValue({}), getBinary: vi.fn(), postBinary: vi.fn(), delete: vi.fn() },
}));

const ORIGINAL_ENV = { ...process.env };

beforeEach(() => {
  vi.resetModules();
  process.env = { ...ORIGINAL_ENV };
  delete process.env.CORS_ALLOWED_ORIGINS;
  delete process.env.WEB_ORIGIN;
});

afterEach(() => {
  process.env = { ...ORIGINAL_ENV };
});

describe("CORS (full app, end to end)", () => {
  it("allows a configured origin in production", async () => {
    process.env.NODE_ENV = "production";
    process.env.CORS_ALLOWED_ORIGINS = "https://app.example.com";
    const { default: app } = await import("../src/app");
    const res = await request(app).options("/api/stock/summary").set("Origin", "https://app.example.com").set("Access-Control-Request-Method", "GET");
    expect(res.headers["access-control-allow-origin"]).toBe("https://app.example.com");
  });

  it("denies an unconfigured origin in production (no ACAO header)", async () => {
    process.env.NODE_ENV = "production";
    process.env.CORS_ALLOWED_ORIGINS = "https://app.example.com";
    const { default: app } = await import("../src/app");
    const res = await request(app).options("/api/stock/summary").set("Origin", "https://evil.example.com").set("Access-Control-Request-Method", "GET");
    expect(res.headers["access-control-allow-origin"]).toBeUndefined();
  });

  it("denies every cross-origin request in production when nothing is configured", async () => {
    process.env.NODE_ENV = "production";
    const { default: app } = await import("../src/app");
    const res = await request(app).options("/api/stock/summary").set("Origin", "https://anything.example.com").set("Access-Control-Request-Method", "GET");
    expect(res.headers["access-control-allow-origin"]).toBeUndefined();
  });

  it("allows the dev-safe default origins (web/'s Vite port, next-app's dev port) in development", async () => {
    process.env.NODE_ENV = "development";
    const { default: app } = await import("../src/app");
    const viteRes = await request(app).options("/api/stock/summary").set("Origin", "http://localhost:5173").set("Access-Control-Request-Method", "GET");
    expect(viteRes.headers["access-control-allow-origin"]).toBe("http://localhost:5173");

    const nextRes = await request(app).options("/api/stock/summary").set("Origin", "http://localhost:3000").set("Access-Control-Request-Method", "GET");
    expect(nextRes.headers["access-control-allow-origin"]).toBe("http://localhost:3000");
  });

  it("honors the legacy WEB_ORIGIN variable when CORS_ALLOWED_ORIGINS is unset", async () => {
    process.env.NODE_ENV = "production";
    process.env.WEB_ORIGIN = "https://legacy.example.com";
    const { default: app } = await import("../src/app");
    const res = await request(app).options("/api/stock/summary").set("Origin", "https://legacy.example.com").set("Access-Control-Request-Method", "GET");
    expect(res.headers["access-control-allow-origin"]).toBe("https://legacy.example.com");
  });
});

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Phase 13, Track C — Priority A test #4. Locks in the Phase 10.1 CORS fix
// (previously only manually spot-checked via `ts-node -e`) into a real
// regression test. Each case re-imports config/env fresh (vi.resetModules)
// since resolveCorsOrigins() runs once at module-load time based on
// process.env at that moment.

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

describe("resolveCorsOrigins (via env.corsAllowedOrigins)", () => {
  it("uses CORS_ALLOWED_ORIGINS (comma-separated) when set, regardless of environment", async () => {
    process.env.NODE_ENV = "production";
    process.env.CORS_ALLOWED_ORIGINS = "https://app.example.com, https://admin.example.com";
    const { env } = await import("../src/config/env");
    expect(env.corsAllowedOrigins).toEqual(["https://app.example.com", "https://admin.example.com"]);
  });

  it("falls back to legacy WEB_ORIGIN as a one-item list when CORS_ALLOWED_ORIGINS is unset", async () => {
    process.env.NODE_ENV = "production";
    process.env.WEB_ORIGIN = "https://legacy.example.com";
    const { env } = await import("../src/config/env");
    expect(env.corsAllowedOrigins).toEqual(["https://legacy.example.com"]);
  });

  it("returns false (deny all cross-origin) in production when neither is set", async () => {
    process.env.NODE_ENV = "production";
    const { env } = await import("../src/config/env");
    expect(env.corsAllowedOrigins).toBe(false);
    expect(env.isProd).toBe(true);
  });

  it("returns the dev-safe default list in non-production when neither is set", async () => {
    process.env.NODE_ENV = "development";
    const { env } = await import("../src/config/env");
    expect(env.corsAllowedOrigins).toEqual(["http://localhost:5173", "http://localhost:3000"]);
    expect(env.isProd).toBe(false);
  });
});

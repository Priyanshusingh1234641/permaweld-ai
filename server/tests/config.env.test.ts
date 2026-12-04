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
  delete process.env.GEM_EXTENSION_ID;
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

  // MASTER TASK v4, Phase 5 — GeM Chrome Extension. "CORS locked to the
  // extension": its chrome-extension:// origin (built from the real
  // extension ID the owner notes after loading unpacked) is the ONLY
  // chrome-extension:// origin ever allowed, and only when configured.
  it("appends the chrome-extension origin to the dev default list when GEM_EXTENSION_ID is set", async () => {
    process.env.NODE_ENV = "development";
    process.env.GEM_EXTENSION_ID = "abcdefghijklmnopabcdefghijklmnop";
    const { env } = await import("../src/config/env");
    expect(env.corsAllowedOrigins).toEqual([
      "http://localhost:5173",
      "http://localhost:3000",
      "chrome-extension://abcdefghijklmnopabcdefghijklmnop",
    ]);
  });

  it("appends the chrome-extension origin to CORS_ALLOWED_ORIGINS when both are set", async () => {
    process.env.NODE_ENV = "production";
    process.env.CORS_ALLOWED_ORIGINS = "https://app.example.com";
    process.env.GEM_EXTENSION_ID = "abcdefghijklmnopabcdefghijklmnop";
    const { env } = await import("../src/config/env");
    expect(env.corsAllowedOrigins).toEqual(["https://app.example.com", "chrome-extension://abcdefghijklmnopabcdefghijklmnop"]);
  });

  it("allows ONLY the extension origin in production when nothing else is set", async () => {
    process.env.NODE_ENV = "production";
    process.env.GEM_EXTENSION_ID = "abcdefghijklmnopabcdefghijklmnop";
    const { env } = await import("../src/config/env");
    expect(env.corsAllowedOrigins).toEqual(["chrome-extension://abcdefghijklmnopabcdefghijklmnop"]);
  });

  it("never allows any chrome-extension origin when GEM_EXTENSION_ID is unset", async () => {
    process.env.NODE_ENV = "production";
    const { env } = await import("../src/config/env");
    expect(env.corsAllowedOrigins).toBe(false);
  });
});

describe("resolveLoginEmailCodeMode (via env.loginEmailCodeMode)", () => {
  beforeEach(() => {
    // env.ts's dotenv.config() refills any var ABSENT from process.env
    // from the real .env file on every fresh import (override: false
    // only skips a var already present) — an empty string, not a
    // delete, is what actually decouples this test from whatever Stage
    // 1/2/3 value the real .env currently carries.
    process.env.LOGIN_EMAIL_CODE_MODE = "";
  });

  it('defaults to "off" when unset', async () => {
    const { env } = await import("../src/config/env");
    expect(env.loginEmailCodeMode).toBe("off");
  });

  it('accepts "new_device"', async () => {
    process.env.LOGIN_EMAIL_CODE_MODE = "new_device";
    const { env } = await import("../src/config/env");
    expect(env.loginEmailCodeMode).toBe("new_device");
  });

  it('accepts "every_login", case-insensitively and trimmed', async () => {
    process.env.LOGIN_EMAIL_CODE_MODE = " EVERY_LOGIN ";
    const { env } = await import("../src/config/env");
    expect(env.loginEmailCodeMode).toBe("every_login");
  });

  it('falls back to "off" (with a warning, not a crash) for an unrecognized value', async () => {
    process.env.LOGIN_EMAIL_CODE_MODE = "always";
    const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
    const { env } = await import("../src/config/env");
    expect(env.loginEmailCodeMode).toBe("off");
    expect(warnSpy).toHaveBeenCalled();
    warnSpy.mockRestore();
  });
});

// Per-person OTP enforcement (owner request, 2026-11-27 — staged
// rollout). isLoginEmailCodeEnforced() is what routes/auth.routes.ts's
// proceedWithPerson() ANDs with the mode check above.
describe("isLoginEmailCodeEnforced (via LOGIN_EMAIL_CODE_ENFORCED_EMAILS)", () => {
  beforeEach(() => {
    // Same dotenv-refill reasoning as the describe block above.
    process.env.LOGIN_EMAIL_CODE_ENFORCED_EMAILS = "";
  });

  it("enforces nobody when unset (the safe default)", async () => {
    const { isLoginEmailCodeEnforced } = await import("../src/config/env");
    expect(isLoginEmailCodeEnforced("priyanshu@permaweld.com")).toBe(false);
    expect(isLoginEmailCodeEnforced(undefined)).toBe(false);
  });

  it("enforces nobody when set to an empty string", async () => {
    process.env.LOGIN_EMAIL_CODE_ENFORCED_EMAILS = "   ";
    const { isLoginEmailCodeEnforced } = await import("../src/config/env");
    expect(isLoginEmailCodeEnforced("priyanshu@permaweld.com")).toBe(false);
  });

  it("enforces only the listed emails, case-insensitively and trimmed", async () => {
    process.env.LOGIN_EMAIL_CODE_ENFORCED_EMAILS = " Priyanshu@Permaweld.com , lijo@permaweld.com ";
    const { isLoginEmailCodeEnforced } = await import("../src/config/env");
    expect(isLoginEmailCodeEnforced("priyanshu@permaweld.com")).toBe(true);
    expect(isLoginEmailCodeEnforced("PRIYANSHU@PERMAWELD.COM")).toBe(true);
    expect(isLoginEmailCodeEnforced("lijo@permaweld.com")).toBe(true);
    expect(isLoginEmailCodeEnforced("someone-else@permaweld.com")).toBe(false);
  });

  it('"*" enforces everyone, including a person with no email at all', async () => {
    process.env.LOGIN_EMAIL_CODE_ENFORCED_EMAILS = "*";
    const { isLoginEmailCodeEnforced } = await import("../src/config/env");
    expect(isLoginEmailCodeEnforced("anyone@example.com")).toBe(true);
    expect(isLoginEmailCodeEnforced(undefined)).toBe(true);
  });

  it("a person with no email is never enforced by list membership (nothing to match)", async () => {
    process.env.LOGIN_EMAIL_CODE_ENFORCED_EMAILS = "priyanshu@permaweld.com";
    const { isLoginEmailCodeEnforced } = await import("../src/config/env");
    expect(isLoginEmailCodeEnforced(undefined)).toBe(false);
  });
});

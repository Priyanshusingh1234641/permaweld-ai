import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import fs from "fs";

// Admin-issued one-time login bypass (owner request, 2026-11-27) —
// single-use, 15-minute, bcrypt-hashed at rest. Same `vi.mock("fs")`
// convention as auth.otp.test.ts.

vi.mock("fs");

function mockedStore(data: Record<string, unknown>) {
  vi.mocked(fs.existsSync).mockReturnValue(true);
  vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(data));
}

describe("loginBypass — issueBypassCode / consumeBypassCode / hasActiveBypassCode", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("issueBypassCode stores a bcrypt hash, never the raw code, with a 15-minute expiry", async () => {
    mockedStore({});
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { issueBypassCode } = await import("../src/auth/loginBypass");

    const before = Date.now();
    const { code, expiresAt } = await issueBypassCode("desk4", "person-1");

    expect(code).toMatch(/^\d{6}$/);
    expect(expiresAt).toBeGreaterThan(before + 14 * 60 * 1000);
    expect(expiresAt).toBeLessThanOrEqual(before + 15 * 60 * 1000 + 1000);

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    const entry = written["desk4::person-1"];
    expect(entry.codeHash).not.toBe(code);
    expect(entry.codeHash).toMatch(/^\$2[aby]\$/);
    expect(entry.expiresAt).toBe(expiresAt);
  });

  it("issuing a new code for the same person replaces any still-pending one", async () => {
    mockedStore({ "desk4::person-1": { codeHash: "stale-hash", expiresAt: Date.now() + 60000 } });
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { issueBypassCode } = await import("../src/auth/loginBypass");

    await issueBypassCode("desk4", "person-1");

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written["desk4::person-1"].codeHash).not.toBe("stale-hash");
  });

  it("consumeBypassCode succeeds for the correct code and deletes the entry (single-use)", async () => {
    const bcrypt = await import("bcrypt");
    mockedStore({ "desk4::person-1": { codeHash: await bcrypt.hash("123456", 10), expiresAt: Date.now() + 60000 } });
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { consumeBypassCode } = await import("../src/auth/loginBypass");

    const first = await consumeBypassCode("desk4", "person-1", "123456");
    expect(first).toBe(true);
    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written["desk4::person-1"]).toBeUndefined();

    // Single-use: feed the just-written (now-empty) store back in and
    // confirm the exact same code no longer works.
    mockedStore(written);
    const second = await consumeBypassCode("desk4", "person-1", "123456");
    expect(second).toBe(false);
  });

  it("consumeBypassCode rejects a wrong code and does NOT delete the entry (a mistype can be retried)", async () => {
    const bcrypt = await import("bcrypt");
    mockedStore({ "desk4::person-1": { codeHash: await bcrypt.hash("123456", 10), expiresAt: Date.now() + 60000 } });
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { consumeBypassCode } = await import("../src/auth/loginBypass");

    const result = await consumeBypassCode("desk4", "person-1", "000000");

    expect(result).toBe(false);
    expect(writeSpy).not.toHaveBeenCalled();
  });

  it("consumeBypassCode rejects and clears an expired code", async () => {
    mockedStore({ "desk4::person-1": { codeHash: "irrelevant", expiresAt: Date.now() - 1000 } });
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { consumeBypassCode } = await import("../src/auth/loginBypass");

    const result = await consumeBypassCode("desk4", "person-1", "123456");

    expect(result).toBe(false);
    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written["desk4::person-1"]).toBeUndefined();
  });

  it("consumeBypassCode with no pending bypass at all returns false, never throws", async () => {
    mockedStore({});
    const { consumeBypassCode } = await import("../src/auth/loginBypass");

    await expect(consumeBypassCode("desk4", "person-1", "123456")).resolves.toBe(false);
  });

  it("a bypass code is scoped to the exact person it was issued for — a different personId on the same username never matches", async () => {
    const bcrypt = await import("bcrypt");
    mockedStore({ "desk4::person-1": { codeHash: await bcrypt.hash("123456", 10), expiresAt: Date.now() + 60000 } });
    const { consumeBypassCode } = await import("../src/auth/loginBypass");

    const result = await consumeBypassCode("desk4", "person-2", "123456");

    expect(result).toBe(false);
  });

  it("hasActiveBypassCode reports true only for an existing, unexpired entry", async () => {
    mockedStore({ "desk4::person-1": { codeHash: "x", expiresAt: Date.now() + 60000 } });
    const { hasActiveBypassCode } = await import("../src/auth/loginBypass");

    expect(hasActiveBypassCode("desk4", "person-1")).toBe(true);
    expect(hasActiveBypassCode("desk4", "person-2")).toBe(false);
  });

  it("hasActiveBypassCode reports false for an expired entry without consuming it", async () => {
    mockedStore({ "desk4::person-1": { codeHash: "x", expiresAt: Date.now() - 1000 } });
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { hasActiveBypassCode } = await import("../src/auth/loginBypass");

    expect(hasActiveBypassCode("desk4", "person-1")).toBe(false);
    expect(writeSpy).not.toHaveBeenCalled();
  });
});

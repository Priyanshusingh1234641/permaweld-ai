import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import fs from "fs";

// otp.ts backs LOGIN_EMAIL_CODE_MODE's pending-code lifecycle: 10-minute
// expiry, 5-attempt cap, bcrypt-hashed at rest, 60s/3-per-hour resend
// throttle. Same `vi.mock("fs")` convention as auth.users.test.ts.

vi.mock("fs");

function mockedStore(data: Record<string, unknown>) {
  vi.mocked(fs.existsSync).mockReturnValue(true);
  vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(data));
}

describe("otp — issueCode / verifyAttempt", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.clearAllMocks();
    vi.useRealTimers();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  it("generateCode produces a zero-padded 6-digit numeric string", async () => {
    const { generateCode } = await import("../src/auth/otp");
    for (let i = 0; i < 20; i++) {
      const code = generateCode();
      expect(code).toMatch(/^\d{6}$/);
    }
  });

  it("issueCode stores a bcrypt hash, never the raw code, with a 10-minute expiry", async () => {
    mockedStore({});
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { issueCode } = await import("../src/auth/otp");

    const before = Date.now();
    await issueCode("desk1", "123456");

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.desk1.codeHash).not.toBe("123456");
    expect(written.desk1.codeHash).toMatch(/^\$2[aby]\$/);
    expect(written.desk1.attempts).toBe(0);
    expect(written.desk1.expiresAt).toBeGreaterThan(before + 9 * 60 * 1000);
    expect(written.desk1.expiresAt).toBeLessThanOrEqual(before + 10 * 60 * 1000 + 1000);
  });

  it("verifyAttempt succeeds for the correct code and clears the entry (single use)", async () => {
    mockedStore({});
    const { issueCode, verifyAttempt } = await import("../src/auth/otp");
    const writeSpy = vi.mocked(fs.writeFileSync);
    await issueCode("desk1", "123456");
    // Feed the just-written store back in as the next readFileSync result.
    mockedStore(JSON.parse(writeSpy.mock.calls[0][1] as string));

    const result = await verifyAttempt("desk1", "123456");

    expect(result).toEqual({ ok: true });
    const written = JSON.parse(writeSpy.mock.calls[1][1] as string);
    expect(written.desk1).toBeUndefined();
  });

  it("verifyAttempt rejects a wrong code and increments attempts without deleting the entry", async () => {
    mockedStore({ desk1: { codeHash: await (await import("bcrypt")).hash("123456", 10), expiresAt: Date.now() + 60000, attempts: 0, lastSentAt: Date.now(), resendCount: 0, windowStart: Date.now() } });
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { verifyAttempt } = await import("../src/auth/otp");

    const result = await verifyAttempt("desk1", "000000");

    expect(result).toEqual({ ok: false, reason: "incorrect" });
    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.desk1.attempts).toBe(1);
  });

  it("verifyAttempt invalidates the code outright on the 5th wrong attempt", async () => {
    mockedStore({ desk1: { codeHash: await (await import("bcrypt")).hash("123456", 10), expiresAt: Date.now() + 60000, attempts: 4, lastSentAt: Date.now(), resendCount: 0, windowStart: Date.now() } });
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { verifyAttempt } = await import("../src/auth/otp");

    const result = await verifyAttempt("desk1", "000000");

    expect(result).toEqual({ ok: false, reason: "too_many_attempts" });
    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.desk1).toBeUndefined();
  });

  it("verifyAttempt rejects an expired code and clears it", async () => {
    mockedStore({ desk1: { codeHash: await (await import("bcrypt")).hash("123456", 10), expiresAt: Date.now() - 1000, attempts: 0, lastSentAt: Date.now(), resendCount: 0, windowStart: Date.now() } });
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { verifyAttempt } = await import("../src/auth/otp");

    const result = await verifyAttempt("desk1", "123456");

    expect(result).toEqual({ ok: false, reason: "expired" });
    expect(JSON.parse(writeSpy.mock.calls[0][1] as string).desk1).toBeUndefined();
  });

  it("verifyAttempt with no pending code returns no_pending_code, never throws", async () => {
    mockedStore({});
    const { verifyAttempt } = await import("../src/auth/otp");

    const result = await verifyAttempt("desk1", "123456");

    expect(result).toEqual({ ok: false, reason: "no_pending_code" });
  });
});

describe("otp — resend throttle (60s cooldown, 3/hour)", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("canResend blocks within the 60-second cooldown since the last send", async () => {
    const now = Date.now();
    mockedStore({ desk1: { codeHash: "x", expiresAt: now + 60000, attempts: 0, lastSentAt: now - 30000, resendCount: 0, windowStart: now } });
    const { canResend } = await import("../src/auth/otp");

    const result = canResend("desk1");

    expect(result.ok).toBe(false);
    expect((result as any).reason).toBe("cooldown");
  });

  it("canResend allows a resend once 60 seconds have passed", async () => {
    const now = Date.now();
    mockedStore({ desk1: { codeHash: "x", expiresAt: now + 60000, attempts: 0, lastSentAt: now - 61000, resendCount: 0, windowStart: now } });
    const { canResend } = await import("../src/auth/otp");

    expect(canResend("desk1")).toEqual({ ok: true });
  });

  it("canResend blocks the 4th resend within the same rolling hour", async () => {
    const now = Date.now();
    mockedStore({ desk1: { codeHash: "x", expiresAt: now + 60000, attempts: 0, lastSentAt: now - 61000, resendCount: 3, windowStart: now - 60000 } });
    const { canResend } = await import("../src/auth/otp");

    const result = canResend("desk1");

    expect(result.ok).toBe(false);
    expect((result as any).reason).toBe("rate_limited");
  });

  it("canResend allows a 4th send once the hour window has rolled over", async () => {
    const now = Date.now();
    mockedStore({ desk1: { codeHash: "x", expiresAt: now + 60000, attempts: 0, lastSentAt: now - 61000, resendCount: 3, windowStart: now - 61 * 60 * 1000 } });
    const { canResend } = await import("../src/auth/otp");

    expect(canResend("desk1")).toEqual({ ok: true });
  });

  it("canResend with no pending code at all returns no_pending_code", async () => {
    mockedStore({});
    const { canResend } = await import("../src/auth/otp");

    expect(canResend("desk1")).toEqual({ ok: false, reason: "no_pending_code" });
  });

  it("resendCode increments resendCount within the same window", async () => {
    const now = Date.now();
    mockedStore({ desk1: { codeHash: "x", expiresAt: now + 60000, attempts: 2, lastSentAt: now - 61000, resendCount: 1, windowStart: now - 60000 } });
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { resendCode } = await import("../src/auth/otp");

    await resendCode("desk1", "654321");

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.desk1.resendCount).toBe(2);
    expect(written.desk1.attempts).toBe(0); // a resend is a fresh code, attempts reset
  });

  it("issueCode (a brand-new /login, not an explicit resend) is never throttled regardless of prior resend history", async () => {
    const now = Date.now();
    mockedStore({ desk1: { codeHash: "x", expiresAt: now + 60000, attempts: 0, lastSentAt: now, resendCount: 3, windowStart: now } });
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { issueCode } = await import("../src/auth/otp");

    await issueCode("desk1", "111111");

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.desk1.resendCount).toBe(0); // issueCode always starts a fresh throttle window
  });
});

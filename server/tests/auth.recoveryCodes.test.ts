import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import fs from "fs";

// md backup recovery codes — one-time use, bcrypt-hashed at rest.

vi.mock("fs");

describe("recoveryCodes — generateRecoveryCodes", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("returns 10 distinct plaintext codes, storing only bcrypt hashes", async () => {
    vi.mocked(fs.existsSync).mockReturnValue(false);
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { generateRecoveryCodes } = await import("../src/auth/recoveryCodes");

    const codes = await generateRecoveryCodes("md1");

    expect(codes).toHaveLength(10);
    expect(new Set(codes).size).toBe(10);
    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.md1).toHaveLength(10);
    written.md1.forEach((hash: string, i: number) => {
      expect(hash).not.toBe(codes[i]);
      expect(hash).toMatch(/^\$2[aby]\$/);
    });
  });

  it("every generated code matches looksLikeRecoveryCode's own shape check", async () => {
    vi.mocked(fs.existsSync).mockReturnValue(false);
    const { generateRecoveryCodes, looksLikeRecoveryCode } = await import("../src/auth/recoveryCodes");

    const codes = await generateRecoveryCodes("md1");

    codes.forEach((code) => expect(looksLikeRecoveryCode(code)).toBe(true));
  });

  it("replaces any existing codes outright rather than appending", async () => {
    vi.mocked(fs.existsSync).mockReturnValue(true);
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify({ md1: ["oldhash1", "oldhash2"] }));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { generateRecoveryCodes } = await import("../src/auth/recoveryCodes");

    await generateRecoveryCodes("md1");

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.md1).toHaveLength(10);
    expect(written.md1).not.toContain("oldhash1");
  });
});

describe("recoveryCodes — consumeRecoveryCode", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("consumes a valid code exactly once (one-time use)", async () => {
    vi.mocked(fs.existsSync).mockReturnValue(false);
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { generateRecoveryCodes, consumeRecoveryCode } = await import("../src/auth/recoveryCodes");
    const codes = await generateRecoveryCodes("md1");
    // Feed the just-written store back in as the next readFileSync result.
    vi.mocked(fs.existsSync).mockReturnValue(true);
    vi.mocked(fs.readFileSync).mockReturnValue(writeSpy.mock.calls[0][1] as string);

    const firstTry = await consumeRecoveryCode("md1", codes[0]);
    expect(firstTry).toBe(true);

    // Second attempt with the SAME code, against the now-updated store.
    vi.mocked(fs.readFileSync).mockReturnValue(writeSpy.mock.calls[1][1] as string);
    const secondTry = await consumeRecoveryCode("md1", codes[0]);
    expect(secondTry).toBe(false);
  });

  it("rejects a code that was never generated, without modifying the store", async () => {
    vi.mocked(fs.existsSync).mockReturnValue(false);
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { generateRecoveryCodes, consumeRecoveryCode } = await import("../src/auth/recoveryCodes");
    await generateRecoveryCodes("md1");
    vi.mocked(fs.existsSync).mockReturnValue(true);
    vi.mocked(fs.readFileSync).mockReturnValue(writeSpy.mock.calls[0][1] as string);
    writeSpy.mockClear();

    const result = await consumeRecoveryCode("md1", "deadbeef00");

    expect(result).toBe(false);
    expect(writeSpy).not.toHaveBeenCalled();
  });

  it("returns false for a user with no recovery codes at all, never throws", async () => {
    vi.mocked(fs.existsSync).mockReturnValue(false);
    const { consumeRecoveryCode } = await import("../src/auth/recoveryCodes");

    await expect(consumeRecoveryCode("nobody", "deadbeef00")).resolves.toBe(false);
  });
});

describe("looksLikeRecoveryCode", () => {
  it("accepts a 10-char hex string", async () => {
    const { looksLikeRecoveryCode } = await import("../src/auth/recoveryCodes");
    expect(looksLikeRecoveryCode("abcdef0123")).toBe(true);
  });

  it("rejects a 6-digit numeric OTP (too short)", async () => {
    const { looksLikeRecoveryCode } = await import("../src/auth/recoveryCodes");
    expect(looksLikeRecoveryCode("123456")).toBe(false);
  });

  it("rejects a non-hex string of the right length", async () => {
    const { looksLikeRecoveryCode } = await import("../src/auth/recoveryCodes");
    expect(looksLikeRecoveryCode("ghijklmnop")).toBe(false);
  });
});

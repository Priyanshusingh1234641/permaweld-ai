import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import fs from "fs";

// Account lockout: 5 wrong passwords -> 15-minute lock. Same `vi.mock("fs")`
// convention as auth.users.test.ts/auth.otp.test.ts.

vi.mock("fs");

function usersFixture() {
  return {
    desk1: { password: "h", role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt" as const },
  };
}

describe("loginSecurity — isLocked", () => {
  it("is false with no lockedUntil at all", async () => {
    const { isLocked } = await import("../src/auth/loginSecurity");
    expect(isLocked({})).toBe(false);
  });

  it("is true while lockedUntil is still in the future", async () => {
    const { isLocked } = await import("../src/auth/loginSecurity");
    expect(isLocked({ lockedUntil: Date.now() + 60000 })).toBe(true);
  });

  it("is false once lockedUntil has passed", async () => {
    const { isLocked } = await import("../src/auth/loginSecurity");
    expect(isLocked({ lockedUntil: Date.now() - 1000 })).toBe(false);
  });
});

describe("loginSecurity — recordFailedPassword / clearFailedPassword", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("increments failedPasswordCount on each wrong password, below the threshold", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify({ desk1: { ...usersFixture().desk1, failedPasswordCount: 2 } }));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { recordFailedPassword } = await import("../src/auth/loginSecurity");

    recordFailedPassword("desk1");

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.desk1.failedPasswordCount).toBe(3);
    expect(written.desk1.lockedUntil).toBeUndefined();
  });

  it("locks the account for 15 minutes on the 5th wrong password, resetting the counter", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify({ desk1: { ...usersFixture().desk1, failedPasswordCount: 4 } }));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { recordFailedPassword } = await import("../src/auth/loginSecurity");

    const before = Date.now();
    recordFailedPassword("desk1");

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.desk1.failedPasswordCount).toBe(0);
    expect(written.desk1.lockedUntil).toBeGreaterThanOrEqual(before + 15 * 60 * 1000 - 1000);
  });

  it("treats a missing failedPasswordCount (pre-existing user) as starting from 0", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { recordFailedPassword } = await import("../src/auth/loginSecurity");

    recordFailedPassword("desk1");

    expect(JSON.parse(writeSpy.mock.calls[0][1] as string).desk1.failedPasswordCount).toBe(1);
  });

  it("does nothing for an unknown username rather than throwing", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { recordFailedPassword } = await import("../src/auth/loginSecurity");

    expect(() => recordFailedPassword("nobody")).not.toThrow();
    expect(writeSpy).not.toHaveBeenCalled();
  });

  it("clearFailedPassword resets the counter and any lock on a correct password", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify({ desk1: { ...usersFixture().desk1, failedPasswordCount: 3, lockedUntil: Date.now() + 60000 } }));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { clearFailedPassword } = await import("../src/auth/loginSecurity");

    clearFailedPassword("desk1");

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.desk1.failedPasswordCount).toBe(0);
    expect(written.desk1.lockedUntil).toBeUndefined();
  });

  it("clearFailedPassword is a no-op write when there was nothing to clear", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { clearFailedPassword } = await import("../src/auth/loginSecurity");

    clearFailedPassword("desk1");

    expect(writeSpy).not.toHaveBeenCalled();
  });
});

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import fs from "fs";

// Trusted devices (LOGIN_EMAIL_CODE_MODE=new_device). Same `vi.mock("fs")`
// convention as auth.users.test.ts — exercises the real users.ts
// read/write path, not a mocked one.

vi.mock("fs");

function usersFixture(trustedDevices: unknown[] = []) {
  return {
    desk1: { password: "h", role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt" as const, trustedDevices },
  };
}

describe("trustedDevices — issueDeviceTrust / isTrustedDevice", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("issueDeviceTrust stores only a hash, never the raw token, with a 30-day expiry", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { issueDeviceTrust } = await import("../src/auth/trustedDevices");

    const token = issueDeviceTrust("desk1", "Chrome on Windows");

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    const device = written.desk1.trustedDevices[0];
    expect(device.tokenHash).not.toBe(token);
    expect(device.label).toBe("Chrome on Windows");
    const expiresInDays = (new Date(device.expiresAt).getTime() - Date.now()) / (24 * 60 * 60 * 1000);
    expect(expiresInDays).toBeGreaterThan(29.9);
    expect(expiresInDays).toBeLessThanOrEqual(30.1);
  });

  it("isTrustedDevice is true for a token that matches a stored, unexpired device", async () => {
    // Round-trip: mint a real token against one fs-mocked store, then feed
    // the resulting record back in as the next readFileSync result.
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { issueDeviceTrust, isTrustedDevice } = await import("../src/auth/trustedDevices");
    const token = issueDeviceTrust("desk1", "Chrome on Windows");
    vi.mocked(fs.readFileSync).mockReturnValue(writeSpy.mock.calls[0][1] as string);

    expect(isTrustedDevice("desk1", token)).toBe(true);
  });

  it("isTrustedDevice is false for a well-formed token for a DIFFERENT user", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { issueDeviceTrust, isTrustedDevice } = await import("../src/auth/trustedDevices");
    const token = issueDeviceTrust("desk1", "Chrome on Windows");
    vi.mocked(fs.readFileSync).mockReturnValue(writeSpy.mock.calls[0][1] as string);

    expect(isTrustedDevice("desk2", token)).toBe(false);
  });

  it("isTrustedDevice is false once the device has been revoked (removed from the user record)", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { issueDeviceTrust, isTrustedDevice } = await import("../src/auth/trustedDevices");
    const token = issueDeviceTrust("desk1", "Chrome on Windows");
    // Simulate revocation: the device no longer appears on the user record,
    // even though the JWT itself is still validly signed/unexpired.
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture([])));

    expect(isTrustedDevice("desk1", token)).toBe(false);
  });

  it("isTrustedDevice is false for garbage input, never throws", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { isTrustedDevice } = await import("../src/auth/trustedDevices");

    expect(isTrustedDevice("desk1", "not-a-real-jwt")).toBe(false);
    expect(isTrustedDevice("desk1", undefined)).toBe(false);
  });
});

describe("trustedDevices — listDevices / revokeDevice / revokeAllDevices", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  function device(id: string) {
    return { id, tokenHash: "hash-" + id, label: `Device ${id}`, createdAt: "2026-01-01T00:00:00.000Z", lastUsedAt: "2026-01-01T00:00:00.000Z", expiresAt: "2026-01-31T00:00:00.000Z" };
  }

  it("listDevices never includes tokenHash", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture([device("a"), device("b")])));
    const { listDevices } = await import("../src/auth/trustedDevices");

    const devices = listDevices("desk1");

    expect(devices).toHaveLength(2);
    expect(devices.every((d) => !("tokenHash" in d))).toBe(true);
  });

  it("revokeDevice removes only the targeted device, keeping the others", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture([device("a"), device("b")])));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { revokeDevice } = await import("../src/auth/trustedDevices");

    const result = revokeDevice("desk1", "a");

    expect(result).toBe(true);
    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.desk1.trustedDevices.map((d: { id: string }) => d.id)).toEqual(["b"]);
  });

  it("revokeDevice returns false for an unknown device id, never writing", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture([device("a")])));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { revokeDevice } = await import("../src/auth/trustedDevices");

    expect(revokeDevice("desk1", "nonexistent")).toBe(false);
    expect(writeSpy).not.toHaveBeenCalled();
  });

  it("revokeAllDevices clears every device", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture([device("a"), device("b")])));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { revokeAllDevices } = await import("../src/auth/trustedDevices");

    revokeAllDevices("desk1");

    expect(JSON.parse(writeSpy.mock.calls[0][1] as string).desk1.trustedDevices).toEqual([]);
  });
});

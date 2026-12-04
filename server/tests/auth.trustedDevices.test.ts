import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import fs from "fs";

// Trusted devices (LOGIN_EMAIL_CODE_MODE=new_device) — per PERSON, not
// per account. Same `vi.mock("fs")` convention as auth.users.test.ts —
// exercises the real users.ts read/write path, not a mocked one.

vi.mock("fs");

function usersFixture(trustedDevices: unknown[] = []) {
  return {
    desk1: { password: "h", role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt" as const, people: [{ id: "p1", name: "Desk One Person", trustedDevices }] },
  };
}

function usersFixtureTwoPeople(p1Devices: unknown[] = [], p2Devices: unknown[] = []) {
  return {
    desk1: {
      password: "h", role: "desk1", name: "Desk One", desk: "Sales", hashAlg: "bcrypt" as const,
      people: [{ id: "p1", name: "Person One", trustedDevices: p1Devices }, { id: "p2", name: "Person Two", trustedDevices: p2Devices }],
    },
  };
}

describe("trustedDevices — issueDeviceTrust / isTrustedDevice", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.clearAllMocks();
    // env.ts's dotenv.config() refills any var ABSENT from process.env
    // from the real .env file on every fresh import (override: false
    // only skips a var already present) — an empty string, not a
    // delete, is what actually decouples this test from whatever Stage
    // 1/2/3 value the real .env currently carries.
    process.env.LOGIN_TRUSTED_DEVICE_EXPIRY = "";
  });

  afterEach(() => {
    vi.restoreAllMocks();
    delete process.env.LOGIN_TRUSTED_DEVICE_EXPIRY;
  });

  it("issueDeviceTrust stores only a hash, never the raw token, with a 30-day expiry", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { issueDeviceTrust } = await import("../src/auth/trustedDevices");

    const token = issueDeviceTrust("desk1", "p1", "Chrome on Windows");

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    const device = written.desk1.people[0].trustedDevices[0];
    expect(device.tokenHash).not.toBe(token);
    expect(device.label).toBe("Chrome on Windows");
    const expiresInDays = (new Date(device.expiresAt).getTime() - Date.now()) / (24 * 60 * 60 * 1000);
    expect(expiresInDays).toBeGreaterThan(29.9);
    expect(expiresInDays).toBeLessThanOrEqual(30.1);
  });

  it("issueDeviceTrust for one person never touches another person's devices on the same account", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixtureTwoPeople([], [{ id: "existing", tokenHash: "x", label: "L", createdAt: "x", lastUsedAt: "x", expiresAt: "2099-01-01" }])));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { issueDeviceTrust } = await import("../src/auth/trustedDevices");

    issueDeviceTrust("desk1", "p1", "Chrome on Windows");

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.desk1.people[0].trustedDevices).toHaveLength(1);
    expect(written.desk1.people[1].trustedDevices).toEqual([{ id: "existing", tokenHash: "x", label: "L", createdAt: "x", lastUsedAt: "x", expiresAt: "2099-01-01" }]);
  });

  it("isTrustedDevice is true for a token that matches a stored, unexpired device for that SAME person", async () => {
    // Round-trip: mint a real token against one fs-mocked store, then feed
    // the resulting record back in as the next readFileSync result.
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { issueDeviceTrust, isTrustedDevice } = await import("../src/auth/trustedDevices");
    const token = issueDeviceTrust("desk1", "p1", "Chrome on Windows");
    vi.mocked(fs.readFileSync).mockReturnValue(writeSpy.mock.calls[0][1] as string);

    expect(isTrustedDevice("desk1", "p1", token)).toBe(true);
  });

  it("isTrustedDevice is false for the SAME account but a DIFFERENT person", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixtureTwoPeople()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { issueDeviceTrust, isTrustedDevice } = await import("../src/auth/trustedDevices");
    const token = issueDeviceTrust("desk1", "p1", "Chrome on Windows");
    vi.mocked(fs.readFileSync).mockReturnValue(writeSpy.mock.calls[0][1] as string);

    expect(isTrustedDevice("desk1", "p2", token)).toBe(false);
  });

  it("isTrustedDevice is false for a well-formed token for a DIFFERENT user", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { issueDeviceTrust, isTrustedDevice } = await import("../src/auth/trustedDevices");
    const token = issueDeviceTrust("desk1", "p1", "Chrome on Windows");
    vi.mocked(fs.readFileSync).mockReturnValue(writeSpy.mock.calls[0][1] as string);

    expect(isTrustedDevice("desk2", "p1", token)).toBe(false);
  });

  it("isTrustedDevice is false once the device has been revoked (removed from the person's record)", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { issueDeviceTrust, isTrustedDevice } = await import("../src/auth/trustedDevices");
    const token = issueDeviceTrust("desk1", "p1", "Chrome on Windows");
    // Simulate revocation: the device no longer appears on the person's
    // record, even though the JWT itself is still validly signed/unexpired.
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture([])));

    expect(isTrustedDevice("desk1", "p1", token)).toBe(false);
  });

  it("isTrustedDevice is false for garbage input or a missing personId, never throws", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { isTrustedDevice } = await import("../src/auth/trustedDevices");

    expect(isTrustedDevice("desk1", "p1", "not-a-real-jwt")).toBe(false);
    expect(isTrustedDevice("desk1", "p1", undefined)).toBe(false);
    expect(isTrustedDevice("desk1", null, "some-token")).toBe(false);
  });
});

// Owner request, 2026-12-04 — daily OTP instead of a 30-day trusted
// device. LOGIN_TRUSTED_DEVICE_EXPIRY is read once at module-load time
// (server/src/config/env.ts), so each test sets process.env BEFORE a
// fresh dynamic import (vi.resetModules()) — the same pattern already
// used throughout this file for mocking fs-backed state.
describe("trustedDevices — LOGIN_TRUSTED_DEVICE_EXPIRY (daily OTP)", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
    delete process.env.LOGIN_TRUSTED_DEVICE_EXPIRY;
  });

  it("unset env keeps the original 30-day expiry unchanged (backward compatible)", async () => {
    // An empty string, not delete() — see the other describe block's own
    // beforeEach comment above for why delete() alone isn't enough here.
    process.env.LOGIN_TRUSTED_DEVICE_EXPIRY = "";
    const { computeTrustedDeviceExpiresAt } = await import("../src/auth/trustedDevices");
    const now = new Date("2026-12-04T10:00:00.000Z");

    const expiresAt = computeTrustedDeviceExpiresAt(now);

    expect(expiresAt.toISOString()).toBe("2027-01-03T10:00:00.000Z"); // exactly +30 days
  });

  it("a bare number of hours (e.g. '24') expires exactly that many hours after issuance", async () => {
    process.env.LOGIN_TRUSTED_DEVICE_EXPIRY = "24";
    const { computeTrustedDeviceExpiresAt } = await import("../src/auth/trustedDevices");
    const now = new Date("2026-12-04T10:00:00.000Z");

    const expiresAt = computeTrustedDeviceExpiresAt(now);

    expect(expiresAt.toISOString()).toBe("2026-12-05T10:00:00.000Z");
  });

  it('"end_of_day_ist" expires at the next 00:00 IST boundary, not 24h after issuance', async () => {
    process.env.LOGIN_TRUSTED_DEVICE_EXPIRY = "end_of_day_ist";
    const { computeTrustedDeviceExpiresAt } = await import("../src/auth/trustedDevices");

    // 2026-12-04T10:00:00Z = 2026-12-04 15:30 IST — next midnight IST is
    // 2026-12-05 00:00 IST = 2026-12-04T18:30:00.000Z.
    const morning = computeTrustedDeviceExpiresAt(new Date("2026-12-04T10:00:00.000Z"));
    expect(morning.toISOString()).toBe("2026-12-04T18:30:00.000Z");

    // Issued later the SAME IST day (2026-12-04T17:00:00Z = 22:30 IST)
    // still expires at the SAME midnight, not 24h after this later issuance.
    const evening = computeTrustedDeviceExpiresAt(new Date("2026-12-04T17:00:00.000Z"));
    expect(evening.toISOString()).toBe("2026-12-04T18:30:00.000Z");

    // Issued just after that midnight (2026-12-04T19:00:00Z = 2026-12-05
    // 00:30 IST) rolls to the FOLLOWING midnight.
    const justAfter = computeTrustedDeviceExpiresAt(new Date("2026-12-04T19:00:00.000Z"));
    expect(justAfter.toISOString()).toBe("2026-12-05T18:30:00.000Z");
  });

  it('an unrecognized LOGIN_TRUSTED_DEVICE_EXPIRY value fails open to the 30-day default, never a crash', async () => {
    process.env.LOGIN_TRUSTED_DEVICE_EXPIRY = "not-a-real-value";
    const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
    const { computeTrustedDeviceExpiresAt } = await import("../src/auth/trustedDevices");
    const now = new Date("2026-12-04T10:00:00.000Z");

    const expiresAt = computeTrustedDeviceExpiresAt(now);

    expect(expiresAt.toISOString()).toBe("2027-01-03T10:00:00.000Z");
    expect(warnSpy).toHaveBeenCalledWith(expect.stringContaining("not-a-real-value"));
    warnSpy.mockRestore();
  });

  it('isTrustedDevice is true BEFORE midnight IST and false AFTER it, for the real issue+check round trip', async () => {
    process.env.LOGIN_TRUSTED_DEVICE_EXPIRY = "end_of_day_ist";
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-04T10:00:00.000Z")); // 2026-12-04 15:30 IST

    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { issueDeviceTrust, isTrustedDevice } = await import("../src/auth/trustedDevices");

    const token = issueDeviceTrust("desk1", "p1", "Chrome on Windows");
    vi.mocked(fs.readFileSync).mockReturnValue(writeSpy.mock.calls[0][1] as string);

    // Still the same IST day, an hour later — no code needed.
    vi.setSystemTime(new Date("2026-12-04T15:00:00.000Z")); // 2026-12-04 20:30 IST
    expect(isTrustedDevice("desk1", "p1", token)).toBe(true);

    // Past the next midnight IST (2026-12-04T18:30:00.000Z) — a code is
    // required again for the next day's first login.
    vi.setSystemTime(new Date("2026-12-04T19:00:00.000Z")); // 2026-12-05 00:30 IST
    expect(isTrustedDevice("desk1", "p1", token)).toBe(false);
  });

  it("daily trust stays scoped per person on a shared login — person A's expiry never grants or revokes person B's trust", async () => {
    process.env.LOGIN_TRUSTED_DEVICE_EXPIRY = "end_of_day_ist";
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-04T10:00:00.000Z"));

    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixtureTwoPeople()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { issueDeviceTrust, isTrustedDevice } = await import("../src/auth/trustedDevices");

    const tokenA = issueDeviceTrust("desk1", "p1", "A's Chrome");
    vi.mocked(fs.readFileSync).mockReturnValue(writeSpy.mock.calls[0][1] as string);

    // Person B never had a device issued at all — never trusted, same
    // day or any other, regardless of A's own trust state.
    expect(isTrustedDevice("desk1", "p1", tokenA)).toBe(true);
    expect(isTrustedDevice("desk1", "p2", tokenA)).toBe(false);

    vi.setSystemTime(new Date("2026-12-04T19:00:00.000Z")); // past midnight IST
    expect(isTrustedDevice("desk1", "p1", tokenA)).toBe(false); // A's own trust expired
    expect(isTrustedDevice("desk1", "p2", tokenA)).toBe(false); // B was never trusted either way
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

    const devices = listDevices("desk1", "p1");

    expect(devices).toHaveLength(2);
    expect(devices.every((d) => !("tokenHash" in d))).toBe(true);
  });

  it("revokeDevice removes only the targeted device, keeping the others", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture([device("a"), device("b")])));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { revokeDevice } = await import("../src/auth/trustedDevices");

    const result = revokeDevice("desk1", "p1", "a");

    expect(result).toBe(true);
    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.desk1.people[0].trustedDevices.map((d: { id: string }) => d.id)).toEqual(["b"]);
  });

  it("revokeDevice never touches a different person's devices", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixtureTwoPeople([device("a")], [device("b")])));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { revokeDevice } = await import("../src/auth/trustedDevices");

    revokeDevice("desk1", "p1", "a");

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.desk1.people[0].trustedDevices).toEqual([]);
    expect(written.desk1.people[1].trustedDevices.map((d: { id: string }) => d.id)).toEqual(["b"]);
  });

  it("revokeDevice returns false for an unknown device id, never writing", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture([device("a")])));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { revokeDevice } = await import("../src/auth/trustedDevices");

    expect(revokeDevice("desk1", "p1", "nonexistent")).toBe(false);
    expect(writeSpy).not.toHaveBeenCalled();
  });

  it("revokeAllDevices clears every device for that person only", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixtureTwoPeople([device("a"), device("b")], [device("c")])));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { revokeAllDevices } = await import("../src/auth/trustedDevices");

    revokeAllDevices("desk1", "p1");

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.desk1.people[0].trustedDevices).toEqual([]);
    expect(written.desk1.people[1].trustedDevices.map((d: { id: string }) => d.id)).toEqual(["c"]);
  });
});

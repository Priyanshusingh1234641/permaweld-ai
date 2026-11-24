import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import fs from "fs";

// resetUserPassword() is the one place a password is ever changed
// (self-service /auth/reset-password AND md-triggered
// /admin/users/:username/reset-password both call it) — tested here in
// isolation against a mocked users.json, same `vi.mock("fs")` convention
// as tests/config.scheduleConfig.test.ts.

vi.mock("fs");

function usersFixture() {
  return {
    md1: { password: "oldhash", role: "md", name: "MD One", desk: "Office", hashAlg: "bcrypt" as const, needsReset: false },
    desk4: { password: "oldhash4", role: "desk4", name: "Desk Four", desk: "Stock", hashAlg: "bcrypt" as const, needsReset: false, tokenVersion: 3 },
  };
}

describe("resetUserPassword", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("sets the new password hash, forces bcrypt, and clears needsReset", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { resetUserPassword } = await import("../src/auth/users");

    const updated = resetUserPassword("desk4", "newbcryptHash");

    expect(updated.password).toBe("newbcryptHash");
    expect(updated.hashAlg).toBe("bcrypt");
    expect(updated.needsReset).toBe(false);
    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.desk4.password).toBe("newbcryptHash");
  });

  it("bumps tokenVersion by exactly 1, invalidating any refresh token minted before this reset", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { resetUserPassword } = await import("../src/auth/users");

    const updated = resetUserPassword("desk4", "newHash");

    expect(updated.tokenVersion).toBe(4); // fixture starts at 3
  });

  it("treats a missing tokenVersion (pre-existing user record) as 0, bumping to 1", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { resetUserPassword } = await import("../src/auth/users");

    const updated = resetUserPassword("md1", "newHash"); // md1 fixture has no tokenVersion field at all

    expect(updated.tokenVersion).toBe(1);
  });

  it("preserves every other field (role, name, desk) unchanged", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { resetUserPassword } = await import("../src/auth/users");

    const updated = resetUserPassword("desk4", "newHash");

    expect(updated.role).toBe("desk4");
    expect(updated.name).toBe("Desk Four");
    expect(updated.desk).toBe("Stock");
  });

  it("throws for an unknown username rather than silently creating one", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { resetUserPassword } = await import("../src/auth/users");

    expect(() => resetUserPassword("not_a_real_user", "newHash")).toThrow("Unknown user: not_a_real_user");
  });

  it("revokes every PERSON's trusted devices (new_device mode) — a changed password must not leave one still skipping the second factor", async () => {
    const fixture = usersFixture();
    (fixture.desk4 as any).people = [
      { id: "p1", name: "Demo Person 04", trustedDevices: [{ id: "dev-1", tokenHash: "h", label: "Chrome", createdAt: "x", lastUsedAt: "x", expiresAt: "x" }] },
      { id: "p2", name: "Priyanshu", trustedDevices: [{ id: "dev-2", tokenHash: "h2", label: "Firefox", createdAt: "x", lastUsedAt: "x", expiresAt: "x" }] },
    ];
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(fixture));
    const { resetUserPassword } = await import("../src/auth/users");

    const updated = resetUserPassword("desk4", "newHash");

    expect(updated.people?.map((p) => p.trustedDevices)).toEqual([[], []]);
    // The people themselves (name/id) are untouched — only their devices clear.
    expect(updated.people?.map((p) => p.name)).toEqual(["Demo Person 04", "Priyanshu"]);
  });
});

// RBAC audit fix (2026-11-19, Fix 2) — setUserActive() is the one place
// `active` is ever changed, mirroring resetUserPassword()'s own test
// shape above.
describe("setUserActive", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("sets active to false and persists it", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { setUserActive } = await import("../src/auth/users");

    const updated = setUserActive("desk4", false);

    expect(updated.active).toBe(false);
    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.desk4.active).toBe(false);
  });

  it("sets active back to true (re-enable)", async () => {
    const fixture = usersFixture();
    fixture.desk4.active = false;
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(fixture));
    const { setUserActive } = await import("../src/auth/users");

    const updated = setUserActive("desk4", true);

    expect(updated.active).toBe(true);
  });

  it("never touches tokenVersion", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { setUserActive } = await import("../src/auth/users");

    const updated = setUserActive("desk4", false); // fixture's desk4 has tokenVersion: 3

    expect(updated.tokenVersion).toBe(3);
  });

  it("preserves every other field (role, name, desk, password) unchanged", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { setUserActive } = await import("../src/auth/users");

    const updated = setUserActive("desk4", false);

    expect(updated.role).toBe("desk4");
    expect(updated.name).toBe("Desk Four");
    expect(updated.desk).toBe("Stock");
    expect(updated.password).toBe("oldhash4");
  });

  it("throws for an unknown username rather than silently creating one", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { setUserActive } = await import("../src/auth/users");

    expect(() => setUserActive("not_a_real_user", false)).toThrow("Unknown user: not_a_real_user");
  });

  it("revokes every person's trusted devices on disable", async () => {
    const fixture = usersFixture();
    (fixture.desk4 as any).people = [{ id: "p1", name: "Demo Person 04", trustedDevices: [{ id: "dev-1", tokenHash: "h", label: "Chrome", createdAt: "x", lastUsedAt: "x", expiresAt: "x" }] }];
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(fixture));
    const { setUserActive } = await import("../src/auth/users");

    const updated = setUserActive("desk4", false);

    expect(updated.people?.[0].trustedDevices).toEqual([]);
  });

  it("does NOT touch people's trustedDevices on re-enable", async () => {
    const fixture = usersFixture();
    (fixture.desk4 as any).people = [{ id: "p1", name: "Demo Person 04", trustedDevices: [{ id: "dev-1", tokenHash: "h", label: "Chrome", createdAt: "x", lastUsedAt: "x", expiresAt: "x" }] }];
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(fixture));
    const { setUserActive } = await import("../src/auth/users");

    const updated = setUserActive("desk4", true);

    expect(updated.people?.[0].trustedDevices).toHaveLength(1);
  });
});

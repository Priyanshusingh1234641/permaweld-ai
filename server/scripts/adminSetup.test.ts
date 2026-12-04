import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import fs from "fs";

// The CLI replacing _tmp_mint_token.ts — every audit entry it writes must
// use the hardcoded "system (Priyanshu)" actor, never a real username,
// since the whole point is to stop admin setup/testing actions from being
// misattributed to a real person. Same `vi.mock("fs")` convention as
// tests/auth.people.test.ts.

vi.mock("fs");

const recordAuditMock = vi.fn().mockResolvedValue(undefined);
vi.mock("../src/services/auditLog", () => ({
  recordAudit: (...args: unknown[]) => recordAuditMock(...args),
}));

function usersFixture() {
  return {
    md: { password: "h", role: "md", name: "MD Account", desk: "Office", hashAlg: "bcrypt" as const, people: [{ id: "p1", name: "Demo Person 02", email: "demo.person02@example.com" }] },
  };
}

beforeEach(() => {
  vi.resetModules();
  vi.clearAllMocks();
  recordAuditMock.mockResolvedValue(undefined);
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("adminSetup CLI — actor is always hardcoded", () => {
  it("add-person records the audit entry as 'system (Priyanshu)', not the target account", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { run } = await import("./adminSetup");

    await run(["add-person", "md", "Test Person", "test@permaweld.com"]);

    expect(recordAuditMock).toHaveBeenCalledWith(
      "system (Priyanshu)",
      "person.added",
      expect.objectContaining({ target_username: "md", person_name: "Test Person" })
    );
  });

  it("create-user hashes the password with bcrypt and records the actor as 'system (Priyanshu)'", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify({}));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { run } = await import("./adminSetup");

    await run(["create-user", "zzz_temp", "a-long-enough-password", "Temp", "desk1", "Sales"]);

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.zzz_temp.password).not.toBe("a-long-enough-password");
    expect(recordAuditMock).toHaveBeenCalledWith("system (Priyanshu)", "user.created", expect.objectContaining({ target_username: "zzz_temp" }));
  });

  it("delete-user records the actor as 'system (Priyanshu)'", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { run } = await import("./adminSetup");

    await run(["delete-user", "md"]);

    expect(recordAuditMock).toHaveBeenCalledWith("system (Priyanshu)", "user.deleted", expect.objectContaining({ target_username: "md" }));
  });

  it("remove-person records the actor as 'system (Priyanshu)' and never writes audit when the person doesn't exist", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { run } = await import("./adminSetup");

    await run(["remove-person", "md", "p1"]);
    expect(recordAuditMock).toHaveBeenCalledWith("system (Priyanshu)", "person.removed", expect.objectContaining({ target_username: "md", person_id: "p1" }));

    recordAuditMock.mockClear();
    process.exitCode = 0;
    await run(["remove-person", "md", "nonexistent"]);
    expect(recordAuditMock).not.toHaveBeenCalled();
    expect(process.exitCode).toBe(1);
    process.exitCode = 0;
  });

  // Owner request, 2026-11-26 — toggling test_qa active only for the
  // duration of a read-only check, never logging the password itself.
  it("set-password hashes the new password with bcrypt, bumps tokenVersion, and records the actor as 'system (Priyanshu)' — never logging the password", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify({ test_qa: { password: "old-hash", role: "md", name: "QA Test User", desk: "Test", hashAlg: "bcrypt" as const, active: false } }));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const logSpy = vi.spyOn(console, "log").mockImplementation(() => {});
    const { run } = await import("./adminSetup");

    await run(["set-password", "test_qa", "a-strong-random-test-password"]);

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.test_qa.password).not.toBe("old-hash");
    expect(written.test_qa.password).not.toContain("a-strong-random-test-password");
    expect(written.test_qa.tokenVersion).toBe(1);
    expect(recordAuditMock).toHaveBeenCalledWith("system (Priyanshu)", "user.password_reset", expect.objectContaining({ target_username: "test_qa" }));
    const loggedOutput = logSpy.mock.calls.map((c) => c.join(" ")).join("\n");
    expect(loggedOutput).not.toContain("a-strong-random-test-password");
    logSpy.mockRestore();
  });

  it("set-active toggles the active flag, records the actor as 'system (Priyanshu)', and rejects anything but true/false", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify({ test_qa: { password: "h", role: "md", name: "QA Test User", desk: "Test", hashAlg: "bcrypt" as const, active: false } }));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { run } = await import("./adminSetup");

    await run(["set-active", "test_qa", "true"]);
    expect(JSON.parse(writeSpy.mock.calls[0][1] as string).test_qa.active).toBe(true);
    expect(recordAuditMock).toHaveBeenCalledWith("system (Priyanshu)", "user.active_changed", expect.objectContaining({ target_username: "test_qa", active: true }));

    recordAuditMock.mockClear();
    await run(["set-active", "test_qa", "false"]);
    expect(JSON.parse(writeSpy.mock.calls[1][1] as string).test_qa.active).toBe(false);
    expect(recordAuditMock).toHaveBeenCalledWith("system (Priyanshu)", "user.active_changed", expect.objectContaining({ target_username: "test_qa", active: false }));
  });

  it("update-person parses --name/--email flags and records the actor as 'system (Priyanshu)'", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { run } = await import("./adminSetup");

    await run(["update-person", "md", "p1", "--name=Renamed", "--email=new@permaweld.com"]);

    expect(recordAuditMock).toHaveBeenCalledWith(
      "system (Priyanshu)",
      "person.updated",
      expect.objectContaining({ target_username: "md", person_id: "p1", name: "Renamed", email: "new@permaweld.com" })
    );
  });

  // Break-glass, added 2026-12-04 — the only way to issue a login-bypass
  // code without an authenticated md session (the HTTP admin route is
  // requireMd, so it can't rescue a session where EVERY md person is
  // locked out). Never logs the plaintext code to the audit trail.
  it("issue-login-bypass prints the plaintext code to the console (never to the audit log) and records the actor as 'system (Priyanshu)'", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const logSpy = vi.spyOn(console, "log").mockImplementation(() => {});
    const { run } = await import("./adminSetup");

    await run(["issue-login-bypass", "md", "p1"]);

    const loggedOutput = logSpy.mock.calls.map((c) => c.join(" ")).join("\n");
    expect(loggedOutput).toMatch(/\d{6}/); // the real 6-digit code appears in console output...
    expect(recordAuditMock).toHaveBeenCalledWith(
      "system (Priyanshu)",
      "person.login_bypass_issued",
      expect.objectContaining({ target_username: "md", person_id: "p1", via: "cli_break_glass" })
    );
    // ...but never inside the audit call's own details (code must never be persisted).
    const auditDetails = recordAuditMock.mock.calls[0][2];
    expect(JSON.stringify(auditDetails)).not.toMatch(/\d{6}/);
    logSpy.mockRestore();
  });

  it("issue-login-bypass fails cleanly for an unknown person, never issuing a code or writing audit", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { run } = await import("./adminSetup");

    await run(["issue-login-bypass", "md", "nonexistent"]);

    expect(recordAuditMock).not.toHaveBeenCalled();
    expect(process.exitCode).toBe(1);
    process.exitCode = 0;
  });

  it("the generic 'audit' command accepts any action/details but always hardcodes the actor — this is the correction-entry path", async () => {
    const { run } = await import("./adminSetup");

    await run(["audit", "audit.correction", JSON.stringify({ corrected_seqs: [44, 45], true_actor: "Priyanshu via setup script" })]);

    expect(recordAuditMock).toHaveBeenCalledWith(
      "system (Priyanshu)",
      "audit.correction",
      expect.objectContaining({ corrected_seqs: [44, 45], true_actor: "Priyanshu via setup script" })
    );
  });
});

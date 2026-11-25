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

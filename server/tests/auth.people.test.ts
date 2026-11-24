import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import fs from "fs";

// Multi-person accounts — people.ts's CRUD over UserRecord.people. Same
// `vi.mock("fs")` convention as auth.users.test.ts/auth.trustedDevices.test.ts.

vi.mock("fs");

function usersFixture() {
  return {
    md: { password: "h", role: "md", name: "MD Account", desk: "Office", hashAlg: "bcrypt" as const, people: [{ id: "p1", name: "Demo Person 02", email: "demo.person02@example.com" }] },
  };
}

beforeEach(() => {
  vi.resetModules();
  vi.clearAllMocks();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("people — listPeople / getPerson", () => {
  it("listPeople returns [] for a user with no people field at all", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify({ desk1: { password: "h", role: "desk1", name: "Desk One", desk: "Sales" } }));
    const { listPeople } = await import("../src/auth/people");
    expect(listPeople("desk1")).toEqual([]);
  });

  it("getPerson finds a person by id", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { getPerson } = await import("../src/auth/people");
    expect(getPerson("md", "p1")).toMatchObject({ id: "p1", name: "Demo Person 02" });
  });

  it("getPerson returns undefined for an unknown id", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { getPerson } = await import("../src/auth/people");
    expect(getPerson("md", "nonexistent")).toBeUndefined();
  });
});

describe("people — addPerson", () => {
  it("appends a new person with a generated id, preserving existing people", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { addPerson } = await import("../src/auth/people");

    const person = addPerson("md", "Priyanshu", "priya@permaweld.com");

    expect(person.name).toBe("Priyanshu");
    expect(typeof person.id).toBe("string");
    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.md.people).toHaveLength(2);
    expect(written.md.people[0].name).toBe("Demo Person 02"); // untouched
    expect(written.md.people[1]).toEqual({ id: person.id, name: "Priyanshu", email: "priya@permaweld.com" });
  });

  it("allows an empty/omitted email", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { addPerson } = await import("../src/auth/people");

    const person = addPerson("md", "Priyanshu");

    expect(person.email).toBeUndefined();
  });
});

describe("people — updatePerson", () => {
  it("updates only the targeted person's fields, leaving others untouched", async () => {
    const fixture = usersFixture();
    fixture.md.people.push({ id: "p2", name: "Demo Person 03", email: undefined as any });
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(fixture));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { updatePerson } = await import("../src/auth/people");

    const updated = updatePerson("md", "p1", { email: "demo.person02.alt@example.com" });

    expect(updated).toMatchObject({ id: "p1", name: "Demo Person 02", email: "demo.person02.alt@example.com" });
    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    // JSON.stringify drops an `email: undefined` property entirely —
    // p2 was never touched, so its shape round-trips unchanged.
    expect(written.md.people[1]).toEqual({ id: "p2", name: "Demo Person 03" });
  });

  it("returns null for an unknown personId, never writing", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { updatePerson } = await import("../src/auth/people");

    expect(updatePerson("md", "nonexistent", { name: "X" })).toBeNull();
    expect(writeSpy).not.toHaveBeenCalled();
  });

  it("an empty-string email clears it (stored as undefined, not an empty string)", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { updatePerson } = await import("../src/auth/people");

    updatePerson("md", "p1", { email: "" });

    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.md.people[0].email).toBeUndefined();
  });
});

describe("people — removePerson", () => {
  it("removes the targeted person, keeping the rest", async () => {
    const fixture = usersFixture();
    fixture.md.people.push({ id: "p2", name: "Demo Person 03", email: undefined as any });
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(fixture));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { removePerson } = await import("../src/auth/people");

    const result = removePerson("md", "p1");

    expect(result).toBe(true);
    const written = JSON.parse(writeSpy.mock.calls[0][1] as string);
    expect(written.md.people.map((p: { id: string }) => p.id)).toEqual(["p2"]);
  });

  it("returns false for an unknown personId, never writing", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const writeSpy = vi.mocked(fs.writeFileSync);
    const { removePerson } = await import("../src/auth/people");

    expect(removePerson("md", "nonexistent")).toBe(false);
    expect(writeSpy).not.toHaveBeenCalled();
  });
});

describe("people — resolveAutoPerson (the skip-the-chooser case)", () => {
  it("returns the one person when exactly one exists", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(usersFixture()));
    const { resolveAutoPerson } = await import("../src/auth/people");

    expect(resolveAutoPerson("md")).toMatchObject({ id: "p1", name: "Demo Person 02" });
  });

  it("returns null when there are zero people", async () => {
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify({ desk1: { password: "h", role: "desk1", name: "Desk One", desk: "Sales" } }));
    const { resolveAutoPerson } = await import("../src/auth/people");

    expect(resolveAutoPerson("desk1")).toBeNull();
  });

  it("returns null when there are two or more (the caller must ask 'Who are you?')", async () => {
    const fixture = usersFixture();
    fixture.md.people.push({ id: "p2", name: "Demo Person 03", email: undefined as any });
    vi.mocked(fs.readFileSync).mockReturnValue(JSON.stringify(fixture));
    const { resolveAutoPerson } = await import("../src/auth/people");

    expect(resolveAutoPerson("md")).toBeNull();
  });
});

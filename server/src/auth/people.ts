import crypto from "crypto";
import { getUser, updateUser, PersonRecord } from "./users";

// Multi-person accounts — a shared login (e.g. "md") covers several real
// people, each with their own email. md-only CRUD via admin.routes.ts,
// each call audited there (not here — mirrors trustedDevices.ts's own
// "pure data layer, caller audits" split).

export function listPeople(username: string): PersonRecord[] {
  return getUser(username)?.people ?? [];
}

export function getPerson(username: string, personId: string): PersonRecord | undefined {
  return listPeople(username).find((p) => p.id === personId);
}

export function addPerson(username: string, name: string, email?: string): PersonRecord {
  const person: PersonRecord = { id: crypto.randomUUID(), name, email: email || undefined };
  const people = [...listPeople(username), person];
  updateUser(username, { people });
  return person;
}

// Returns null if the person doesn't exist, mirroring trustedDevices.ts's
// revokeDevice()'s own "false means not found" convention — admin.routes.ts
// turns that into a 404, never a silent no-op.
export function updatePerson(username: string, personId: string, patch: { name?: string; email?: string }): PersonRecord | null {
  const people = listPeople(username);
  const index = people.findIndex((p) => p.id === personId);
  if (index === -1) return null;
  const updated: PersonRecord = {
    ...people[index],
    ...(patch.name !== undefined ? { name: patch.name } : {}),
    ...(patch.email !== undefined ? { email: patch.email || undefined } : {}),
  };
  const next = [...people];
  next[index] = updated;
  updateUser(username, { people: next });
  return updated;
}

export function removePerson(username: string, personId: string): boolean {
  const people = listPeople(username);
  if (!people.some((p) => p.id === personId)) return false;
  updateUser(username, { people: people.filter((p) => p.id !== personId) });
  return true;
}

// The "skip the chooser" case (LOGIN_EMAIL_CODE_MODE's /login) — exactly
// one person, no identity question needed. Returns null for 0 or 2+
// people (0 means "no verification contact configured"; 2+ means the
// caller must ask "Who are you?").
export function resolveAutoPerson(username: string): PersonRecord | null {
  const people = listPeople(username);
  return people.length === 1 ? people[0] : null;
}

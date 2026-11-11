import fs from "fs";
import path from "path";

const USERS_FILE = path.resolve(__dirname, "../../../users.json");

export interface UserRecord {
  password: string;
  role: string;
  name: string;
  desk: string;
  hashAlg?: "legacy_sha256" | "bcrypt";
  needsReset?: boolean;
  // Bumped on every password reset (self-service or admin-triggered) so
  // a refresh token minted before the reset — otherwise a plain stateless
  // JWT with no server-side session store — stops working. jwt.ts embeds
  // the version a refresh token was issued with; auth.routes.ts's /refresh
  // rejects a mismatch, forcing a real re-login. Absent (pre-existing
  // user record) is treated as 0.
  tokenVersion?: number;
}

export function loadUsers(): Record<string, UserRecord> {
  const raw = fs.readFileSync(USERS_FILE, "utf-8");
  return JSON.parse(raw);
}

export function saveUsers(users: Record<string, UserRecord>) {
  fs.writeFileSync(USERS_FILE, JSON.stringify(users, null, 4), "utf-8");
}

export function getUser(username: string): UserRecord | undefined {
  const users = loadUsers();
  if (users[username]) return users[username];
  const key = Object.keys(users).find((k) => k.toLowerCase() === username.toLowerCase());
  return key ? users[key] : undefined;
}

export function updateUser(username: string, patch: Partial<UserRecord>) {
  const users = loadUsers();
  if (!users[username]) throw new Error(`Unknown user: ${username}`);
  users[username] = { ...users[username], ...patch };
  saveUsers(users);
}

export function createUser(username: string, record: UserRecord) {
  const users = loadUsers();
  if (users[username]) throw new Error(`User already exists: ${username}`);
  users[username] = record;
  saveUsers(users);
}

export function deleteUser(username: string) {
  const users = loadUsers();
  delete users[username];
  saveUsers(users);
}

// The ONE place a password is ever changed (self-service /auth/reset-
// password AND md-triggered /admin/users/:username/reset-password both
// call this — never a second, slightly-different copy of "set password +
// bump tokenVersion"). Always moves the record to bcrypt and clears
// needsReset, matching every pre-existing reset path's own behavior.
export function resetUserPassword(username: string, passwordHash: string): UserRecord {
  const users = loadUsers();
  const existing = users[username];
  if (!existing) throw new Error(`Unknown user: ${username}`);
  const updated: UserRecord = {
    ...existing,
    password: passwordHash,
    hashAlg: "bcrypt",
    needsReset: false,
    tokenVersion: (existing.tokenVersion ?? 0) + 1,
  };
  users[username] = updated;
  saveUsers(users);
  return updated;
}

export function renameUser(oldUsername: string, newUsername: string) {
  const users = loadUsers();
  if (!users[oldUsername]) throw new Error(`Unknown user: ${oldUsername}`);
  if (oldUsername !== newUsername && users[newUsername]) throw new Error(`User already exists: ${newUsername}`);
  const record = users[oldUsername];
  delete users[oldUsername];
  users[newUsername] = record;
  saveUsers(users);
}

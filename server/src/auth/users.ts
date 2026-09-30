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

export function renameUser(oldUsername: string, newUsername: string) {
  const users = loadUsers();
  if (!users[oldUsername]) throw new Error(`Unknown user: ${oldUsername}`);
  if (oldUsername !== newUsername && users[newUsername]) throw new Error(`User already exists: ${newUsername}`);
  const record = users[oldUsername];
  delete users[oldUsername];
  users[newUsername] = record;
  saveUsers(users);
}

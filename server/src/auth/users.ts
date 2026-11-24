import fs from "fs";
import path from "path";

const USERS_FILE = path.resolve(__dirname, "../../../users.json");

// Multi-person accounts — a shared login (e.g. "md") covers several real
// people, each with their own email. Replaces the single account-level
// `email` field a prior pass added (no real account ever had a value in
// it) — the login code now goes only to whichever person is logging in,
// never a shared address. Managed via server/src/auth/people.ts, md-only,
// audited. Trusted devices live per-person (LOGIN_EMAIL_CODE_MODE=
// new_device skips the second factor per person, not per account).
export interface PersonRecord {
  id: string;
  name: string;
  email?: string;
  trustedDevices?: { id: string; tokenHash: string; label: string; createdAt: string; lastUsedAt: string; expiresAt: string }[];
}

export interface UserRecord {
  password: string;
  role: string;
  name: string;
  desk: string;
  people?: PersonRecord[];
  hashAlg?: "legacy_sha256" | "bcrypt";
  needsReset?: boolean;
  // Bumped on every password reset (self-service or admin-triggered) so
  // a refresh token minted before the reset — otherwise a plain stateless
  // JWT with no server-side session store — stops working. jwt.ts embeds
  // the version a refresh token was issued with; auth.routes.ts's /refresh
  // rejects a mismatch, forcing a real re-login. Absent (pre-existing
  // user record) is treated as 0.
  tokenVersion?: number;
  // RBAC audit fix (2026-11-19, Fix 2) — md-only Enable/Disable
  // (admin.routes.ts's POST /users/:username/active). Absent (every
  // pre-existing user record) is treated as active — only an explicit
  // `false` disables a user. Checked in auth.routes.ts's /login,
  // /reset-password, and /refresh, and in middleware/auth.ts's
  // requireAuth (Fix 3) so a disabled user is rejected on their very
  // next request, not just at their next login.
  active?: boolean;
  // Account lockout (server/src/auth/loginSecurity.ts) — 5 wrong passwords
  // locks the account for 15 minutes. failedPasswordCount resets to 0 on
  // any correct password; lockedUntil (epoch ms) is only ever checked, not
  // decremented — once `Date.now() > lockedUntil` the lock is simply over.
  failedPasswordCount?: number;
  lockedUntil?: number;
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
    // A changed password must not leave an already-trusted device still
    // able to skip the second factor (trustedDevices.ts's
    // isTrustedDevice()) — same "revoke everything on reset" posture
    // tokenVersion already applies to sessions above. Devices are now
    // per-person, so every person on the account gets cleared.
    people: (existing.people ?? []).map((p) => ({ ...p, trustedDevices: [] })),
  };
  users[username] = updated;
  saveUsers(users);
  return updated;
}

// RBAC audit fix (2026-11-19, Fix 2) — the one place `active` is ever
// changed, mirroring resetUserPassword()'s own "one place, one patch
// shape" convention. Deliberately does NOT touch tokenVersion — a
// disabled user's already-issued access token is still rejected on the
// very next request by requireAuth's own `active` check (Fix 3), so
// there's no stale-session gap to additionally close by forcing a
// re-login the way a password reset does.
export function setUserActive(username: string, active: boolean): UserRecord {
  const users = loadUsers();
  const existing = users[username];
  if (!existing) throw new Error(`Unknown user: ${username}`);
  const updated: UserRecord = {
    ...existing,
    active,
    // Disabling revokes every person's trusted devices too (spec
    // requirement) — only on disable, never on re-enable, mirroring this
    // function's own existing "never touches tokenVersion" asymmetry above.
    ...(active === false ? { people: (existing.people ?? []).map((p) => ({ ...p, trustedDevices: [] })) } : {}),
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

// One-time migration: mark existing unsalted-SHA256 users.json entries as
// legacy so the login flow forces a bcrypt password reset on next login,
// instead of silently re-hashing an already-weak digest.
import { loadUsers, saveUsers } from "../src/auth/users";

const users = loadUsers();
let changed = 0;

for (const username of Object.keys(users)) {
  const u = users[username];
  if (!u.hashAlg) {
    u.hashAlg = "legacy_sha256";
    u.needsReset = true;
    changed++;
  }
}

saveUsers(users);
console.log(`Migrated ${changed} user(s) to legacy_sha256 + needsReset.`);

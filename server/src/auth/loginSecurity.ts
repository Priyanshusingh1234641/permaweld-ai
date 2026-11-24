import { getUser, updateUser, UserRecord } from "./users";

// Account lockout — 5 wrong passwords locks the account for 15 minutes.
// One place, one patch shape, mirroring resetUserPassword()/
// setUserActive()'s own convention in users.ts.
const MAX_FAILED_ATTEMPTS = 5;
const LOCKOUT_MS = 15 * 60 * 1000;

export function isLocked(user: Pick<UserRecord, "lockedUntil">): boolean {
  return Boolean(user.lockedUntil && user.lockedUntil > Date.now());
}

// Called on every wrong password. Reaching MAX_FAILED_ATTEMPTS locks the
// account and resets the counter — a fresh lockout window starts counting
// from 0 once it expires, rather than staying permanently one-attempt-
// away from re-locking.
export function recordFailedPassword(username: string): void {
  const user = getUser(username);
  if (!user) return;
  const count = (user.failedPasswordCount ?? 0) + 1;
  if (count >= MAX_FAILED_ATTEMPTS) {
    updateUser(username, { failedPasswordCount: 0, lockedUntil: Date.now() + LOCKOUT_MS });
  } else {
    updateUser(username, { failedPasswordCount: count });
  }
}

// Called on every correct password (lockout check already passed by the
// time this runs) — a successful login clears the strike count.
export function clearFailedPassword(username: string): void {
  const user = getUser(username);
  if (!user || (!user.failedPasswordCount && !user.lockedUntil)) return;
  updateUser(username, { failedPasswordCount: 0, lockedUntil: undefined });
}

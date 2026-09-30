import fs from "fs";
import path from "path";

// Phase 14, Part 3 — a simple, same-machine, single-process guard against
// two Express processes on the same machine both starting the 3 legacy
// cron jobs (and the 2 isolated Smart Feature schedulers), which would
// otherwise double-fire every job (duplicate emails for the non-idempotent
// legacy jobs). This is NOT distributed locking and does NOT coordinate
// across multiple servers/hosts — a real multi-server deployment still
// needs its own solution (this was Phase 10 finding #4, and remains only
// partially addressed by this file; see PHASE14_SCHEDULER_SAFETY_AUDIT.md).
//
// Mechanism: a PID file. If it exists and names a PID that is still alive,
// another process already owns scheduling — this process skips starting
// any scheduler (but still serves HTTP normally; failing to acquire the
// lock is not a fatal error). If the file is missing, unreadable, or names
// a PID that is no longer running (e.g. a previous process crashed without
// cleaning up), this process claims the lock and proceeds.

const DEFAULT_LOCK_PATH = path.resolve(__dirname, "../../.scheduler.lock");

function isProcessAlive(pid: number): boolean {
  if (!Number.isInteger(pid) || pid <= 0) return false;
  try {
    // Signal 0 sends nothing — it only checks whether the process exists
    // and is signalable. Works identically on Windows and POSIX in Node.
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

// Tracked per lock-path (not a single shared flag) so releasing one lock
// can never be affected by whether a different lock path was acquired —
// relevant for tests exercising multiple lock files in one process, and
// simply more correct in general.
const ownedLockPaths = new Set<string>();

export function acquireSchedulerLock(lockPath: string = DEFAULT_LOCK_PATH): boolean {
  try {
    if (fs.existsSync(lockPath)) {
      const raw = fs.readFileSync(lockPath, "utf-8").trim();
      const existingPid = Number(raw);
      if (isProcessAlive(existingPid)) {
        return false; // another live process on this machine already owns scheduling
      }
      // Stale lock (process crashed or was killed without cleanup) — safe to reclaim.
    }
    fs.writeFileSync(lockPath, String(process.pid), "utf-8");
    ownedLockPaths.add(lockPath);
    return true;
  } catch (err) {
    // Filesystem trouble (permissions, read-only disk, etc.) must never
    // block the HTTP server from starting — fail open with a clear log,
    // exactly like the existing Kill Switch check's own fail-open design.
    console.warn(`[schedulerLock] Could not acquire scheduler lock (${(err as Error).message}) — proceeding without it.`);
    return true;
  }
}

export function releaseSchedulerLock(lockPath: string = DEFAULT_LOCK_PATH): void {
  if (!ownedLockPaths.has(lockPath)) return;
  try {
    if (fs.existsSync(lockPath)) {
      const raw = fs.readFileSync(lockPath, "utf-8").trim();
      if (Number(raw) === process.pid) {
        fs.unlinkSync(lockPath);
      }
    }
  } catch {
    // Best-effort cleanup only — a leftover lock file naming a now-dead PID
    // is already handled safely by acquireSchedulerLock() on the next start.
  }
  ownedLockPaths.delete(lockPath);
}

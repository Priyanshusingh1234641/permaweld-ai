import { afterEach, beforeEach, describe, expect, it } from "vitest";
import fs from "fs";
import os from "os";
import path from "path";
import { acquireSchedulerLock, releaseSchedulerLock } from "../src/services/schedulerLock";

// Phase 14, Part 3 — same-machine duplicate-scheduler guard. Every test
// uses its own isolated temp lock file path (never the real
// server/.scheduler.lock), so this never interferes with a real running
// server or with other tests. No real cron job or scheduler is started by
// any test here.

let lockPath: string;

beforeEach(() => {
  lockPath = path.join(os.tmpdir(), `permaweld_scheduler_lock_test_${Date.now()}_${Math.random().toString(36).slice(2)}.lock`);
});

afterEach(() => {
  releaseSchedulerLock(lockPath);
  if (fs.existsSync(lockPath)) fs.unlinkSync(lockPath);
});

describe("acquireSchedulerLock", () => {
  it("acquires the lock when no lock file exists", () => {
    expect(fs.existsSync(lockPath)).toBe(false);
    const acquired = acquireSchedulerLock(lockPath);
    expect(acquired).toBe(true);
    expect(fs.existsSync(lockPath)).toBe(true);
    expect(fs.readFileSync(lockPath, "utf-8").trim()).toBe(String(process.pid));
  });

  it("refuses to acquire when the lock file names a still-alive PID", () => {
    // The current test process's own PID is, by definition, alive.
    fs.writeFileSync(lockPath, String(process.pid), "utf-8");
    const acquired = acquireSchedulerLock(lockPath);
    expect(acquired).toBe(false);
  });

  it("reclaims a stale lock naming a PID that is no longer running", () => {
    // A PID astronomically unlikely to be a real running process.
    fs.writeFileSync(lockPath, "999999", "utf-8");
    const acquired = acquireSchedulerLock(lockPath);
    expect(acquired).toBe(true);
    expect(fs.readFileSync(lockPath, "utf-8").trim()).toBe(String(process.pid));
  });

  it("reclaims a lock file with unreadable/corrupt content", () => {
    fs.writeFileSync(lockPath, "not-a-pid", "utf-8");
    const acquired = acquireSchedulerLock(lockPath);
    expect(acquired).toBe(true);
  });

  it("fails open (returns true) if the lock directory does not exist and cannot be written to", () => {
    const unwritablePath = path.join(os.tmpdir(), "permaweld_does_not_exist_dir", "sub", "lock.lock");
    const acquired = acquireSchedulerLock(unwritablePath);
    expect(acquired).toBe(true); // fail-open, never blocks server startup
  });
});

describe("releaseSchedulerLock", () => {
  it("removes the lock file when this process owns it", () => {
    acquireSchedulerLock(lockPath);
    expect(fs.existsSync(lockPath)).toBe(true);
    releaseSchedulerLock(lockPath);
    expect(fs.existsSync(lockPath)).toBe(false);
  });

  it("does nothing if this process never acquired a lock", () => {
    fs.writeFileSync(lockPath, "999999", "utf-8");
    // Never called acquireSchedulerLock in this test — release must not
    // delete a lock file this process doesn't own.
    releaseSchedulerLock(lockPath);
    expect(fs.existsSync(lockPath)).toBe(true);
  });
});

import { describe, expect, it, vi } from "vitest";
import { handleUncaughtException, handleUnhandledRejection } from "../src/services/crashHandlers";

// Production Readiness Remediation — PRODUCTION_READINESS_AUDIT.md R1
// (CRITICAL): this process previously had no global unhandledRejection/
// uncaughtException handler, so a single uncaught async error anywhere
// could crash the whole Express process for every concurrent user. These
// tests exercise the real handler logic (extracted from server/src/
// index.ts, which has real side effects on import and is never imported
// by a test) with injected log/exit functions — no real process.exit()
// is ever called by this suite.

describe("handleUnhandledRejection", () => {
  it("logs the real error message and a stack excerpt for an Error reason", () => {
    const log = vi.fn();
    const err = new Error("a bad thing happened");
    handleUnhandledRejection(err, { log });

    expect(log).toHaveBeenCalledWith(expect.stringContaining("[unhandledRejection]"), "a bad thing happened");
  });

  it("handles a non-Error rejection reason without throwing", () => {
    const log = vi.fn();
    expect(() => handleUnhandledRejection("a raw string rejection", { log })).not.toThrow();
    expect(log).toHaveBeenCalledWith(expect.stringContaining("[unhandledRejection]"), "a raw string rejection");
  });

  it("never calls exit — an unhandled rejection alone must not take the process down", () => {
    const log = vi.fn();
    const exit = vi.fn();
    handleUnhandledRejection(new Error("x"), { log, exit });
    expect(exit).not.toHaveBeenCalled();
  });
});

describe("handleUncaughtException", () => {
  it("logs the error and closes the server, then exits with code 1", () => {
    const log = vi.fn();
    const exit = vi.fn();
    const close = vi.fn((cb: () => void) => cb());
    const err = new Error("synchronous boom");

    handleUncaughtException(err, { close }, { log, exit, exitDelayMs: 50 });

    expect(log).toHaveBeenCalledWith(expect.stringContaining("[uncaughtException]"), "synchronous boom");
    expect(close).toHaveBeenCalledTimes(1);
    expect(exit).toHaveBeenCalledWith(1);
  });

  it("still exits even if server.close() itself throws synchronously", () => {
    const log = vi.fn();
    const exit = vi.fn();
    const close = vi.fn(() => {
      throw new Error("close failed");
    });

    handleUncaughtException(new Error("boom"), { close }, { log, exit, exitDelayMs: 50 });

    expect(exit).toHaveBeenCalledWith(1);
  });

  it("the force-exit timer fires if server.close() never calls back", async () => {
    vi.useFakeTimers();
    try {
      const log = vi.fn();
      const exit = vi.fn();
      const close = vi.fn(); // never invokes its callback — simulates a hung close()

      handleUncaughtException(new Error("boom"), { close }, { log, exit, exitDelayMs: 100 });
      expect(exit).not.toHaveBeenCalled();

      vi.advanceTimersByTime(100);
      expect(exit).toHaveBeenCalledWith(1);
    } finally {
      vi.useRealTimers();
    }
  });
});

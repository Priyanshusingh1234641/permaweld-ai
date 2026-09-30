// Production Readiness Remediation (PRODUCTION_READINESS_AUDIT.md R1,
// CRITICAL) — the logic behind server/src/index.ts's global
// unhandledRejection/uncaughtException handlers, extracted into its own
// module so it can be unit-tested directly (index.ts itself has real
// side effects on import — app.listen(), starting 8 cron schedulers — so
// it is never imported by a test, matching the exact same reasoning
// Phase 14 already documented for why app.ts/index.ts were split).
export interface CrashHandlerDeps {
  log?: (...args: unknown[]) => void;
  exit?: (code: number) => void;
  exitDelayMs?: number;
}

export interface CloseableServer {
  close(callback: () => void): unknown;
}

// unhandledRejection: registering ANY listener for this event is itself
// the fix — it replaces Node's default "throw" (crash-the-whole-process)
// behavior with a logged, diagnosable event. Deliberately never calls
// exit(): an unhandled rejection is very often a single bad request's
// async error that slipped past a try/catch, not proof the whole process
// is in a corrupted state.
export function handleUnhandledRejection(reason: unknown, deps: CrashHandlerDeps = {}): void {
  const log = deps.log ?? console.error;
  const message = reason instanceof Error ? reason.message : String(reason);
  const stackExcerpt = reason instanceof Error && reason.stack ? reason.stack.split("\n").slice(0, 5).join("\n") : undefined;
  log("[unhandledRejection] (process kept alive — see server/src/index.ts comment):", message);
  if (stackExcerpt) log(stackExcerpt);
}

// uncaughtException: Node's own guidance is that the process may be in a
// genuinely inconsistent state after a synchronous uncaught exception —
// unlike an unhandled rejection, continuing to serve requests is not
// assumed safe here. Performs a CONTROLLED shutdown (stop accepting new
// connections, let in-flight ones finish via server.close()'s callback,
// then exit) rather than Node's own abrupt default crash or silently
// limping on. A force-exit timer is the fallback if server.close() never
// calls back (e.g. a connection that never finishes) — it is unref()'d so
// it can never itself keep the process alive if the clean path finishes
// first.
export function handleUncaughtException(err: Error, server: CloseableServer, deps: CrashHandlerDeps = {}): void {
  const log = deps.log ?? console.error;
  const exit = deps.exit ?? ((code: number) => process.exit(code));
  log("[uncaughtException] Initiating a controlled shutdown:", err.message);
  if (err.stack) log(err.stack.split("\n").slice(0, 5).join("\n"));

  const forceExit = setTimeout(() => exit(1), deps.exitDelayMs ?? 5000);
  if (typeof (forceExit as NodeJS.Timeout).unref === "function") (forceExit as NodeJS.Timeout).unref();

  try {
    server.close(() => exit(1));
  } catch {
    exit(1);
  }
}

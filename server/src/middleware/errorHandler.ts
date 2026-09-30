import { NextFunction, Request, Response } from "express";

// Phase 57 — a pyClient (axios) call to FastAPI that itself returned a
// real 4xx (a 403 RBAC rejection, a 409 "confirm overwrite" conflict — see
// agent_core/daily_reporting/opening_balances.py's
// OpeningBalanceOverwriteRequiresConfirmationError — a 400 validation
// error, etc.) carries that status on `err.response.status`. Detected
// live while verifying Phase 57's opening-balance overwrite protection:
// every route in this codebase using the standard `catch (err) {
// next(err); }` pattern (confirmed via grep — this is all of them,
// including the pre-existing Phase 36A recommendation-outcome 409 flow)
// was silently flattening that real status to a generic 500, because
// errorHandler() below never looked at it. The one existing frontend test
// asserting 409-handling (learning-intelligence-page.test.tsx) only ever
// mocked the API client directly, so it never exercised this real,
// live Express error-handling path — this defect was invisible until a
// real HTTP call was made.
function isAxiosErrorWithStatus(err: unknown): err is { response: { status: number; data?: unknown }; message: string } {
  if (typeof err !== "object" || err === null || !("response" in err)) return false;
  const response = (err as { response?: unknown }).response;
  return typeof response === "object" && response !== null && typeof (response as { status?: unknown }).status === "number";
}

// Production Readiness Remediation (PRODUCTION_READINESS_AUDIT.md R7) —
// a plain (non-Axios) Error's `.message` is returned to the client
// verbatim by design (see middleware.errorHandler.test.ts's own
// "still returns a 500 with a safe error message" — an existing,
// deliberately-tested contract this fix does not change). The one
// concrete, narrow risk the audit named is a Node filesystem error
// (ENOENT/EACCES/etc.) whose message embbeds an absolute Windows server
// path (this app's only real deployment target) — redact only that
// specific pattern from what's sent to the CLIENT. The server-side log
// (console.error below) always keeps the real, unredacted message —
// only the HTTP response is sanitized.
const WINDOWS_ABS_PATH = /[A-Za-z]:\\(?:[^\\/:*?"<>|\r\n]+\\)*[^\\/:*?"<>|\r\n]*/g;

function redactFilesystemPaths(message: string): string {
  return message.replace(WINDOWS_ABS_PATH, "[server path redacted]");
}

export function errorHandler(err: unknown, _req: Request, res: Response, _next: NextFunction) {
  const rawMessage = err instanceof Error ? err.message : "Internal server error";
  // Phase 43 — never console.error() the raw error object. For an Axios
  // error (e.g. any pyClient call failing, including /api/ai/chat) the raw
  // object's `config`/`request` carry the full outgoing HTTP request,
  // headers included — which contains the x-internal-secret used for
  // Express<->FastAPI auth. Log only a safe summary: message + a short
  // stack excerpt, never the full error object.
  const stackExcerpt = err instanceof Error && err.stack ? err.stack.split("\n").slice(0, 3).join("\n") : undefined;
  console.error("Request error:", rawMessage, stackExcerpt ? `\n${stackExcerpt}` : "");

  // Forward a real 4xx from FastAPI (and its {"detail": ...} body, the
  // FastAPI HTTPException convention already used throughout this
  // codebase) verbatim — never as an opaque 500. A genuine unexpected
  // failure (FastAPI unreachable, a real 5xx, a non-axios error) still
  // falls through to 500 exactly as before this fix — no existing
  // behavior for those cases changes.
  if (isAxiosErrorWithStatus(err) && err.response.status >= 400 && err.response.status < 500) {
    const data = err.response.data as { detail?: unknown; error?: unknown } | undefined;
    // detail/error comes from FastAPI's own trusted HTTPException body —
    // never redacted (it never contains a raw server filesystem path by
    // convention throughout this codebase's routers). Only the
    // rawMessage fallback (used when the body has neither field) needs
    // redaction, since that string can originate from a raw Node error.
    const detail = data?.detail ?? data?.error ?? redactFilesystemPaths(rawMessage);
    res.status(err.response.status).json({ error: detail });
    return;
  }

  res.status(500).json({ error: redactFilesystemPaths(rawMessage) });
}

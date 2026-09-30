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

export function errorHandler(err: unknown, _req: Request, res: Response, _next: NextFunction) {
  const message = err instanceof Error ? err.message : "Internal server error";
  // Phase 43 — never console.error() the raw error object. For an Axios
  // error (e.g. any pyClient call failing, including /api/ai/chat) the raw
  // object's `config`/`request` carry the full outgoing HTTP request,
  // headers included — which contains the x-internal-secret used for
  // Express<->FastAPI auth. Log only a safe summary: message + a short
  // stack excerpt, never the full error object.
  const stackExcerpt = err instanceof Error && err.stack ? err.stack.split("\n").slice(0, 3).join("\n") : undefined;
  console.error("Request error:", message, stackExcerpt ? `\n${stackExcerpt}` : "");

  // Forward a real 4xx from FastAPI (and its {"detail": ...} body, the
  // FastAPI HTTPException convention already used throughout this
  // codebase) verbatim — never as an opaque 500. A genuine unexpected
  // failure (FastAPI unreachable, a real 5xx, a non-axios error) still
  // falls through to 500 exactly as before this fix — no existing
  // behavior for those cases changes.
  if (isAxiosErrorWithStatus(err) && err.response.status >= 400 && err.response.status < 500) {
    const data = err.response.data as { detail?: unknown; error?: unknown } | undefined;
    const detail = data?.detail ?? data?.error ?? message;
    res.status(err.response.status).json({ error: detail });
    return;
  }

  res.status(500).json({ error: message });
}

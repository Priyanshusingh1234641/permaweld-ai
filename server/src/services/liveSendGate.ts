// Mirrors agent_core/notifications/live_send_gate.py's own parsing of the
// SAME two env vars (no new ones added — nothing in .env changes) so
// Express can compute whether a person's email could actually receive a
// login code WITHOUT a cross-service round trip to FastAPI. Used only for
// the login chooser's "available" flag (server/src/routes/auth.routes.ts)
// — the real, authoritative gate is still report_sender.
// send_email_with_pdf's own check on the FastAPI side; this is a
// best-effort UI hint, not a security boundary (the server-side block in
// /login still applies even if this function were ever wrong).

export function isLiveSendEnabled(): boolean {
  return (process.env.LIVE_SEND_ENABLED ?? "false").trim().toLowerCase() === "true";
}

function getAllowedRecipients(): Set<string> {
  const raw = process.env.LIVE_SEND_ALLOWED_RECIPIENTS ?? "";
  return new Set(
    raw
      .split(",")
      .map((r) => r.trim().toLowerCase())
      .filter(Boolean)
  );
}

export function isRecipientAllowed(recipient: string | undefined): boolean {
  if (!recipient) return false;
  return getAllowedRecipients().has(recipient.trim().toLowerCase());
}

// Urgent fix, 2026-12-04 — real incident: OTP Stage 2 put lijo/manikantan/
// jagdish/manju in LOGIN_CODE_ALLOWED_RECIPIENTS (deliberately NOT in the
// general LIVE_SEND_ALLOWED_RECIPIENTS, which stays priyanshu-only — see
// agent_core/notifications/live_send_gate.py's own split). canReceiveLoginCode()
// below was only ever updated on the Python side (is_recipient_allowed_
// for_login_code, the real gate the dedicated /send-login-code route
// uses) — this TS mirror, used ONLY for the picker's "available" UI
// hint, was never updated to match, so every one of those 4 people
// showed up greyed out even though the real send (auth.routes.ts's
// proceedWithPerson -> sendLoginCode -> /send-login-code) already
// worked correctly for them. Same union as the Python side: a recipient
// is allowed for a login code if EITHER list covers them.
function getLoginCodeAllowedRecipients(): Set<string> {
  const raw = process.env.LOGIN_CODE_ALLOWED_RECIPIENTS ?? "";
  return new Set(
    raw
      .split(",")
      .map((r) => r.trim().toLowerCase())
      .filter(Boolean)
  );
}

export function isRecipientAllowedForLoginCode(recipient: string | undefined): boolean {
  if (!recipient) return false;
  const r = recipient.trim().toLowerCase();
  return getAllowedRecipients().has(r) || getLoginCodeAllowedRecipients().has(r);
}

// A person can actually receive a login code only when live-send is on
// AND their specific email is allowed by EITHER allowlist AND they have
// an email at all.
export function canReceiveLoginCode(email: string | undefined): boolean {
  return isLiveSendEnabled() && isRecipientAllowedForLoginCode(email);
}

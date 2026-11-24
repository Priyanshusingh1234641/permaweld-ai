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

// A person can actually receive a login code only when live-send is on
// AND their specific email is allowlisted AND they have an email at all.
export function canReceiveLoginCode(email: string | undefined): boolean {
  return isLiveSendEnabled() && isRecipientAllowed(email);
}

// INCIDENT FIX, 2026-12-07 — "staff login OTP emails are not arriving."
//
// Diagnosing that incident took forensics across four log files because
// of a plain gap: the login-code send path produced NO record at all.
// notify.sendLoginCode() -> POST /notifications/send-login-code ->
// report_sender.send_email_with_pdf() returns a detailed result dict on
// every call, and nobody wrote it anywhere. The FastAPI access log shows
// only "POST /notifications/send-login-code 200 OK" — a 200 that means
// "the endpoint ran", never "the mail was accepted".
//
// This module closes that gap. Every login-code send attempt — success
// or failure — is recorded to the hash-chained audit log, and a failure
// additionally alerts the owner by email.
//
// What is NEVER recorded or sent anywhere here: the code itself. The
// recipient is masked the same way report_sender._mask_email() does it,
// so a leaked log cannot be used to enumerate staff addresses either.
import { recordAudit } from "./auditLog";
import { sendPlainEmailTo } from "./notify";

/** Owner-only. Never a staff address — a send-failure alert must not
 *  itself depend on the delivery path that is currently failing for
 *  staff, and must never be a way to mail someone unexpected. */
export const ALERT_RECIPIENT = "priyanshu@permaweld.com";

/** Owner decision, 2026-12-07: alert on the FIRST failure immediately,
 *  then at most one per hour. A Gmail outage would otherwise send one
 *  alert per login attempt, which buries the signal it is meant to
 *  raise. Every failure is still audited regardless of this throttle. */
export const ALERT_THROTTLE_MS = 60 * 60 * 1000;

let lastAlertAtMs: number | null = null;

/** Test seam — the throttle is module state, so a hermetic test must be
 *  able to start from a known position rather than depend on order. */
export function resetLoginCodeAlertThrottle(): void {
  lastAlertAtMs = null;
}

/** Same shape as report_sender._mask_email(): keep the first 3
 *  characters of the local part, keep the domain, drop the rest. */
export function maskEmail(email: string): string {
  const at = email.indexOf("@");
  if (at < 0) return "***";
  const local = email.slice(0, at);
  const domain = email.slice(at);
  return `${local.slice(0, 3)}***${domain}`;
}

export interface LoginCodeSendOutcome {
  success: boolean;
  message: string;
}

/**
 * Record one login-code send attempt, and alert the owner if it failed.
 *
 * Never throws and never rejects: this is observability wrapped around a
 * login, and a logging or alerting failure must not be able to block a
 * member of staff from signing in. That is the same rule alertMd()
 * already follows for its own notifications.
 */
export async function observeLoginCodeSend(
  username: string,
  recipientEmail: string,
  outcome: LoginCodeSendOutcome,
  now: number = Date.now()
): Promise<void> {
  const masked = maskEmail(recipientEmail);
  try {
    await recordAudit(username, outcome.success ? "login.code_sent" : "login.code_send_failed", {
      recipient_masked: masked,
      success: outcome.success,
      // report_sender's own message — "blocked: not in allowlist",
      // "blocked: live send disabled", an SMTP refusal listing, or the
      // exception text. Never contains the code.
      message: outcome.message,
    });
  } catch {
    // audit write failed — still try to alert below
  }

  if (outcome.success) return;

  if (lastAlertAtMs !== null && now - lastAlertAtMs < ALERT_THROTTLE_MS) return;
  lastAlertAtMs = now;

  try {
    await sendPlainEmailTo(
      ALERT_RECIPIENT,
      "Permaweld AI — a login code could NOT be sent",
      `A login code failed to send.\n\n` +
        `Account:   ${username}\n` +
        `Recipient: ${masked}\n` +
        `Reason:    ${outcome.message}\n\n` +
        `That person cannot sign in until this is resolved. Further alerts ` +
        `are suppressed for one hour; every failure is still recorded in ` +
        `the audit log as login.code_send_failed.`
    );
  } catch {
    // Nothing further to do — the audit entry above is the durable record.
  }
}

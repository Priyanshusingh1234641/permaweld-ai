import { loadUsers } from "../auth/users";
import { pyClient } from "./pyClient";

// Reuses the existing plain-text email path exactly as
// fastapi_service/routers/notifications.py's own /send-email callers do
// (pdf_bytes=b"") — report_sender.send_email_with_pdf() already returns
// {success:false, message:"blocked: not in allowlist"} / "blocked: live
// send disabled" when a recipient can't actually receive mail, which the
// callers below inspect to decide "block login, never silently skip the
// code."
interface SendEmailResult {
  success: boolean;
  message: string;
}

async function sendPlainEmail(toEmail: string, subject: string, bodyText: string, fromName?: string): Promise<SendEmailResult> {
  try {
    return await pyClient.post<SendEmailResult>("/notifications/send-email", {
      to_emails: [toEmail],
      subject,
      body_text: bodyText,
      ...(fromName ? { from_name: fromName } : {}),
    });
  } catch (err: any) {
    return { success: false, message: err?.message ?? "send failed" };
  }
}

// Owner request, 2026-12-04 (OTP Stage 2 prep) — the ONE caller allowed
// to reach the dedicated POST /notifications/send-login-code route,
// which is the only server-side path that checks the narrower
// LOGIN_CODE_ALLOWED_RECIPIENTS allowlist (union with the general
// LIVE_SEND_ALLOWED_RECIPIENTS — see report_sender.send_email_with_pdf's
// own docstring). alertMd() below, and every other sender in this app,
// keeps calling sendPlainEmail() -> /notifications/send-email, which
// only ever checks the general allowlist — never this one.
async function sendLoginCodeEmail(toEmail: string, subject: string, bodyText: string, fromName?: string): Promise<SendEmailResult> {
  try {
    return await pyClient.post<SendEmailResult>("/notifications/send-login-code", {
      to_email: toEmail,
      subject,
      body_text: bodyText,
      ...(fromName ? { from_name: fromName } : {}),
    });
  } catch (err: any) {
    return { success: false, message: err?.message ?? "send failed" };
  }
}

// Exact copy per the spec — nothing added, nothing omitted. `code` is the
// only variable part.
export function loginCodeEmailBody(code: string): string {
  return `Your Permaweld AI login code is ${code}. Valid for 10 minutes. If this wasn't you, contact Priyanshu.`;
}

// "Permaweld Security" (owner request, 2026-11-27) — distinct from the
// "Permaweld Reports" display name every other email through
// /notifications/send-email uses (report_sender.py's own default,
// unchanged here), so a login code is visibly distinguishable from a
// report in an inbox.
const LOGIN_CODE_FROM_NAME = "Permaweld Security";

// INCIDENT FIX, 2026-12-07 — the owner-alert path in
// services/loginCodeObserver.ts needs to send one plain email and
// nothing else. Deliberately exported as its own narrow function rather
// than exporting sendPlainEmail itself: this one hardcodes a single
// recipient parameter and carries no from_name, so it can never become
// a general-purpose staff mailer by accident. It goes through
// /notifications/send-email, which checks only the GENERAL allowlist —
// so it can only ever reach LIVE_SEND_ALLOWED_RECIPIENTS (priyanshu),
// never the wider login-code list.
export function sendPlainEmailTo(toEmail: string, subject: string, bodyText: string): Promise<SendEmailResult> {
  return sendPlainEmail(toEmail, subject, bodyText);
}

export function sendLoginCode(email: string, code: string): Promise<SendEmailResult> {
  return sendLoginCodeEmail(email, "Your Permaweld AI login code", loginCodeEmailBody(code), LOGIN_CODE_FROM_NAME);
}

// Best-effort — notifies every active md ACCOUNT's own PEOPLE who have an
// email on file (multi-person accounts — an md account can be 2-3 real
// people) that a login was blocked. Never throws: a notification failure
// must never mask or block the real response already decided by the
// caller.
export async function alertMd(message: string): Promise<void> {
  try {
    const users = loadUsers();
    const mdEmails = Object.values(users)
      .filter((u) => u.role === "md" && u.active !== false)
      .flatMap((u) => u.people ?? [])
      .map((p) => p.email)
      .filter((email): email is string => Boolean(email));
    await Promise.all(mdEmails.map((email) => sendPlainEmail(email, "Permaweld AI — login blocked", message)));
  } catch {
    // Never let an alerting failure affect the login response.
  }
}

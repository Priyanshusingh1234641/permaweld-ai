import { apiGet, apiPost } from "./client";
import type { GenerateReplyResult, GmailEmail, GmailStatus } from "@/types/gmail";

// Reuses the identical Express routes web/src/pages/Gmail.tsx calls
// (server/src/routes/gmail.routes.ts) — md/desk1/desk2/desk3.
//
// KNOWN ENVIRONMENT LIMITATION (confirmed live this session, not a code
// bug): this dev environment's Python venv is missing the `google-auth`
// family of packages (`google.oauth2`) — not declared in requirements.txt
// at all, pre-existing and unrelated to this migration. Every one of
// these calls 500s with `ModuleNotFoundError: No module named
// 'google.oauth2'` until that dependency is installed. See
// BATCH6_COMPLETION_REPORT.md.
//
// Only the 4 real actions the legacy page actually uses are wired up
// here — /search, /stats, /categorize, /mark-read, /send, /send-reply
// are real backend endpoints the legacy UI never called, and are
// deliberately NOT surfaced (per "do not invent functionality," and
// because /send*/ are irreversible real-email actions never added
// without being asked).
export function getGmailStatus(role: string) {
  return apiGet<GmailStatus>(`/api/gmail/status/${role}`);
}

export function gmailConnectUrl(role: string) {
  return `/api/gmail/connect/${role}`;
}

export function getGmailEmails(role: string, maxResults = 15) {
  return apiGet<{ emails: GmailEmail[] }>(`/api/gmail/emails/${role}?max_results=${maxResults}&unread_only=false`);
}

export function generateGmailReply(role: string, email: GmailEmail) {
  return apiPost<GenerateReplyResult>(`/api/gmail/generate-reply/${role}`, { email });
}

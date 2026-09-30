import { apiPost } from "./client";

// Phase 12, Part 8. MANUAL TRIGGER ONLY — never called automatically.
// md-only (server/src/routes/notifications.routes.ts), Kill-Switch gated
// server-side (fastapi_service/routers/notifications.py::send_daily_briefing).
export interface DailyBriefingSendResult {
  status: "sent" | "skipped";
  reason?: string;
  recipients?: string[];
  send_result?: unknown;
}

export function sendDailyBriefing(toEmails: string[]) {
  return apiPost<DailyBriefingSendResult>("/api/notifications/send-daily-briefing", { to_emails: toEmails });
}

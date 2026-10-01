import { apiGet, apiPost } from "./client";
import type { AllSchedulerStatusResponse, SchedulerStatusResponse, WhatsappSettingsResponse } from "@/types/settings";

// Reuses the identical Express routes web/src/pages/Settings.tsx calls
// (server/src/routes/settings.routes.ts, server/src/routes/scheduler.routes.ts) —
// md-only. Secret fields (Twilio/GreenAPI/CallMeBot tokens, Gmail app
// password) come back pre-masked by the backend (server/src/services/envFile.ts) —
// never unmasked or logged client-side. Saves are real, live credential
// writes — never called during this migration's own verification.
export function getWhatsappSettings() {
  return apiGet<WhatsappSettingsResponse>("/api/settings/whatsapp");
}

export function saveWhatsappSettings(form: Record<string, string>) {
  return apiPost<{ status: string }>("/api/settings/whatsapp", form);
}

export function getEmailSettings() {
  return apiGet<{ config: Record<string, string> }>("/api/settings/email");
}

export function saveEmailSettings(form: Record<string, string>) {
  return apiPost<{ status: string }>("/api/settings/email", form);
}

export function getSchedulerStatus() {
  return apiGet<SchedulerStatusResponse>("/api/scheduler/status");
}

// Phase 63 — all 8 registered schedulers in one call, for the Automation
// Center's new "Scheduled Jobs" section. Read-only; reuses the same
// md-only /api/scheduler/* gate as getSchedulerStatus() above.
export function getAllSchedulerStatus() {
  return apiGet<AllSchedulerStatusResponse>("/api/scheduler/status/all");
}

export function runSchedulerJobNow(job: string) {
  return apiPost<{ status: string }>(`/api/scheduler/run/${encodeURIComponent(job)}`);
}

import { apiDelete, apiGet, apiPost } from "./client";
import type { AllSchedulerStatusResponse, AutomationConfigResponse, SchedulerStatusResponse, SchedulesResponse, WhatsappSettingsResponse } from "@/types/settings";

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

// Phase 64 — manual "Run Now" for any of the 10 job keys /status/all
// reports (the 3 "core" jobs included, via their own key). Separate from
// runSchedulerJobNow above (which only ever took the 3 core job names) —
// this is additive, not a replacement.
export function runScheduledJobByKey(jobKey: string) {
  return apiPost<{ status: string }>(`/api/scheduler/run-job/${encodeURIComponent(jobKey)}`);
}

export function getAutomationConfig() {
  return apiGet<AutomationConfigResponse>("/api/agent-core/operations/automation-config");
}

export function setAutomationConfig(jobKey: string, enabled: boolean) {
  return apiPost<{ job_key: string; enabled: boolean }>("/api/agent-core/operations/automation-config/set", {
    job_key: jobKey,
    enabled,
  });
}

// MASTER TASK v4, Phase 8 — centralized schedule-time config, md-only.
// Setting/clearing an override takes effect on the server's NEXT RESTART,
// not live — server/src/config/scheduleConfig.ts reads it once at module
// load time, so every mutation response flags restartRequired: true.
export function getSchedules() {
  return apiGet<SchedulesResponse>("/api/scheduler/schedules");
}

export function setScheduleOverride(jobKey: string, cron: string) {
  return apiPost<{ status: string; restartRequired: boolean }>(`/api/scheduler/schedules/${encodeURIComponent(jobKey)}`, { cron });
}

export function clearScheduleOverride(jobKey: string) {
  return apiDelete<{ status: string; restartRequired: boolean }>(`/api/scheduler/schedules/${encodeURIComponent(jobKey)}`);
}

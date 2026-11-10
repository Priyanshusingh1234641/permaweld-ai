export interface WhatsappConfigStatus {
  active_provider: string;
  any_configured: boolean;
}

export interface WhatsappSettingsResponse {
  config: Record<string, string>;
  status: WhatsappConfigStatus;
}

export interface SchedulerJobStatus {
  lastRun: string | null;
  lastResult?: string;
}

export interface SchedulerStatusResponse {
  status: Record<string, SchedulerJobStatus>;
}

// Phase 63 — the uniform "all 8 schedulers" aggregation
// (server/src/routes/scheduler.routes.ts's new GET /status/all). `status`
// is intentionally loose (Record<string, unknown>) rather than
// SchedulerJobStatus: each scheduler's own status object carries extra,
// domain-specific fields beyond lastRun/lastResult (e.g. lastSummary),
// which this type must not discard.
export interface SchedulerJobEntry {
  key: string;
  label: string;
  schedule: string;
  status: { lastRun: string | null; lastResult?: string | null; lastError?: string } & Record<string, unknown>;
}

export interface AllSchedulerStatusResponse {
  jobs: SchedulerJobEntry[];
}

// Phase 64 — per-job enable/disable state (agent_core/operations/automation_config.py).
// Keyed by the exact same job key /status/all already uses.
export interface AutomationJobConfig {
  enabled: boolean;
  updated_at: string | null;
  updated_by: string | null;
}

export interface AutomationConfigResponse {
  jobs: Record<string, AutomationJobConfig>;
}

// MASTER TASK v4, Phase 8 — centralized schedule-time config
// (server/src/config/scheduleConfig.ts). Keyed by the exact same job key
// /status/all and the automation enable/disable config already use.
export interface JobSchedule {
  jobKey: string;
  defaultCron: string;
  overrideCron: string | null;
  effectiveCron: string;
}

export interface SchedulesResponse {
  schedules: JobSchedule[];
}

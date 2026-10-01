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

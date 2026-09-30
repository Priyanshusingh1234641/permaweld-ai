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

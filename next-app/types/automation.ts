// Mirrors agent_core/operations/{kill_switch,circuit_breaker,
// failure_tracker,rate_limiter,workflow_tracker,automation_status}.py
// verbatim.
import type { ComponentName, ComponentHealth } from "./health";

export interface KillSwitchHistoryEntry {
  changed_by: string;
  role: string;
  previous_value: boolean;
  new_value: boolean;
  reason: string | null;
  timestamp: string;
}

export interface KillSwitchStatus {
  active: boolean;
  history: KillSwitchHistoryEntry[];
}

export type CircuitState = "closed" | "open" | "half_open";

export interface CircuitBreakerState {
  name: string;
  state: CircuitState;
  consecutive_failures: number;
  failure_threshold: number;
  recovery_timeout_seconds: number;
}

export interface FailureRecord {
  failure_id: string;
  component: string;
  workflow_id: string | null;
  event_id: string | null;
  agent: string | null;
  error_type: string;
  error_message: string;
  timestamp: string;
  recoverable: boolean;
  retry_count: number;
}

export interface FailureSummary {
  total_failures: number;
  by_component: Record<string, number>;
  recoverable_count: number;
  non_recoverable_count: number;
}

export interface WorkflowRun {
  run_id: string;
  domain_event_type: string | null;
  event_id: string | null;
  status: "running" | "SUCCESS" | "PARTIAL_SUCCESS" | "FAILED" | "BLOCKED";
  data_quality: "HIGH" | "MEDIUM" | "LOW" | null;
  started_at: string;
  finished_at: string | null;
}

export interface RateLimiterInfo {
  limit: number;
  window_seconds: number;
}

export interface AutomationStatus {
  system_status: "healthy" | "degraded" | "failed";
  checked_at: string;
  kill_switch: KillSwitchStatus;
  active_workflows: number;
  failed_workflows: number;
  recent_workflows: WorkflowRun[];
  recent_failures: FailureRecord[];
  failure_summary: FailureSummary;
  circuit_breakers: Record<string, CircuitBreakerState>;
  event_rate_limits: Record<string, RateLimiterInfo>;
  last_activity: string | null;
  data_quality_summary: Record<string, number>;
  component_health: Record<ComponentName, ComponentHealth>;
}

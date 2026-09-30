// Mirrors agent_core/operations/component_health.py + automation_health.py
// verbatim. See PHASE8_FRONTEND_ARCHITECTURE_AUDIT.md §6 for the endpoint.

export type HealthStatus = "healthy" | "degraded" | "failed" | "unknown";

export interface AgentDetail {
  agent_id: string;
  agent_name: string;
  description: string;
  // null when the agent's module exposes no capability-shaped constant
  // (e.g. tally_agent) — never guessed by the frontend.
  capabilities: string[] | null;
}

export interface ComponentHealthDetails {
  // agent_registry
  registered_agents?: string[];
  missing_expected_agents?: string[];
  agent_details?: AgentDetail[];
  // event_router
  routed_event_types?: string[];
  generic_event_types?: string[];
  unrouted_event_types?: string[];
  // multi_agent_orchestrator
  safe_trigger_types?: string[];
  // approval_engine
  pending_approvals?: number;
  total_tracked_approvals?: number;
  approver_roles?: string[];
  // safe_action_framework
  safe_action_types?: string[];
  forbidden_action_types?: string[];
  // activity_logging
  log_path?: string;
  log_file_exists?: boolean;
  writable?: boolean | null;
}

export interface ComponentHealth {
  component: string;
  status: HealthStatus;
  checked_at: string;
  details: ComponentHealthDetails;
  errors: string[];
}

export const COMPONENT_ORDER = [
  "agent_registry",
  "event_router",
  "multi_agent_orchestrator",
  "approval_engine",
  "safe_action_framework",
  "activity_logging",
] as const;

export type ComponentName = (typeof COMPONENT_ORDER)[number];

export interface AutomationHealth {
  overall_status: HealthStatus;
  checked_at: string;
  components: Record<ComponentName, ComponentHealth>;
}

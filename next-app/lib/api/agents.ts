// Agent Registry / health — GET /api/agent-core/operations/health. There is
// no separate "list agents" endpoint; the health check's own
// agent_registry component carries agent_details (Phase 8 backend
// addition, see PHASE8_FRONTEND_ARCHITECTURE_AUDIT.md §6).
import { apiGet } from "./client";
import type { AutomationHealth, AgentDetail } from "@/types/health";

export function getAutomationHealth() {
  return apiGet<AutomationHealth>("/api/agent-core/operations/health");
}

export function extractAgentDetails(health: AutomationHealth): AgentDetail[] {
  return health.components.agent_registry?.details.agent_details ?? [];
}

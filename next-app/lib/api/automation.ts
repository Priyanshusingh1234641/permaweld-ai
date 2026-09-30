import { apiGet, apiPost } from "./client";
import type { AutomationStatus, KillSwitchStatus } from "@/types/automation";

export function getAutomationStatus() {
  return apiGet<AutomationStatus>("/api/agent-core/operations/automation-status");
}

export function getKillSwitch() {
  return apiGet<KillSwitchStatus>("/api/agent-core/operations/kill-switch");
}

export function activateKillSwitch(reason?: string) {
  return apiPost<KillSwitchStatus>("/api/agent-core/operations/kill-switch/activate", { reason });
}

export function deactivateKillSwitch(reason?: string) {
  return apiPost<KillSwitchStatus>("/api/agent-core/operations/kill-switch/deactivate", { reason });
}

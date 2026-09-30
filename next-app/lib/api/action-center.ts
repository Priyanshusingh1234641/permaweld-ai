import { apiGet, apiPost } from "./client";
import type { ActionCenterSummary } from "@/types/action-center";
import type { ApprovalRecord, ActionRecord } from "@/types/approvals";

// Phase 38 — Management Action Center. md-only (server/src/routes/
// actionCenter.routes.ts). Role/username always come from the
// authenticated JWT server-side, never sent from this client.
export function getActionCenter() {
  return apiGet<ActionCenterSummary>("/api/action-center");
}

export function approveAction(actionId: string, note?: string) {
  return apiPost<ApprovalRecord>(`/api/action-center/${encodeURIComponent(actionId)}/approve`, { note });
}

export function rejectAction(actionId: string, note?: string) {
  return apiPost<ApprovalRecord>(`/api/action-center/${encodeURIComponent(actionId)}/reject`, { note });
}

export function executeAction(actionId: string, idempotencyKey?: string) {
  return apiPost<ActionRecord>(`/api/action-center/${encodeURIComponent(actionId)}/execute`, { idempotency_key: idempotencyKey });
}

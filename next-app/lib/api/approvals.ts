import { apiGet, apiPost } from "./client";
import type { ApprovalRecord, ApprovalState, ActionRecord } from "@/types/approvals";

export function listApprovals(state?: ApprovalState) {
  const qs = state ? `?state=${encodeURIComponent(state)}` : "";
  return apiGet<{ approvals: ApprovalRecord[] }>(`/api/agent-core/approvals${qs}`);
}

export function getApproval(id: string) {
  return apiGet<ApprovalRecord>(`/api/agent-core/approvals/${encodeURIComponent(id)}`);
}

export function beginReview(id: string, note?: string) {
  return apiPost<ApprovalRecord>(`/api/agent-core/approvals/${encodeURIComponent(id)}/review`, { note });
}

export function approveApproval(id: string, note?: string) {
  return apiPost<ApprovalRecord>(`/api/agent-core/approvals/${encodeURIComponent(id)}/approve`, { note });
}

export function rejectApproval(id: string, note?: string) {
  return apiPost<ApprovalRecord>(`/api/agent-core/approvals/${encodeURIComponent(id)}/reject`, { note });
}

export function executeApproval(id: string, actionType: string, idempotencyKey?: string) {
  return apiPost<ActionRecord>(`/api/agent-core/approvals/${encodeURIComponent(id)}/execute`, {
    action_type: actionType,
    idempotency_key: idempotencyKey,
  });
}

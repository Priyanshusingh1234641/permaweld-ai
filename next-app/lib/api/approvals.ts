import { apiGet, apiPost } from "./client";
import type { ApprovalRecord, ApprovalState, ActionRecord, UnifiedPendingResponse } from "@/types/approvals";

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

// MASTER TASK v4, Phase 7 — "ONE unified /approvals page lists all
// pending actions." Reject is handled generically here; approve stays
// a link to the item's own originating page (related_page) — each
// draft type's real approve form needs its own type-specific input.
export function listUnifiedPendingApprovals() {
  return apiGet<UnifiedPendingResponse>("/api/agent-core/approvals/unified");
}

export function rejectUnifiedPendingApproval(sourceType: string, itemId: string, reason?: string) {
  return apiPost(`/api/agent-core/approvals/unified/${encodeURIComponent(sourceType)}/${encodeURIComponent(itemId)}/reject`, { reason });
}

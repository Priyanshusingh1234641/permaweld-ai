import { apiGet, apiPost, apiPostBlob } from "./client";
import type { RfqDraftRecord } from "@/types/rfq";

// Smart RFQ Quote Agent — MASTER TASK v4, Phase 1. Reuses the identical
// Express routes (server/src/routes/quotation.routes.ts) — md/desk1/
// desk2 for drafting, md-only for approve/reject.
export function createRfqDraft(rfqText: string) {
  return apiPost<RfqDraftRecord>("/api/quotation/rfq/draft", { rfq_text: rfqText });
}

export function getRfqDrafts(status?: RfqDraftRecord["status"]) {
  const query = status ? `?status=${status}` : "";
  return apiGet<{ drafts: RfqDraftRecord[] }>(`/api/quotation/rfq/drafts${query}`);
}

export function getRfqDraft(draftId: string) {
  return apiGet<RfqDraftRecord>(`/api/quotation/rfq/drafts/${encodeURIComponent(draftId)}`);
}

export interface ApproveRfqDraftPayload {
  client: { name: string; address?: string; city?: string; state?: string; pincode?: string; gstin?: string; state_code?: string };
  overrides?: Record<string, number>;
}

// Returns the generated PDF blob, exactly like generateQuotation() does
// for the existing /generate endpoint — the real quote_no is then read
// back from the draft record itself (GET /rfq/drafts/:id), never
// parsed out of a response header here.
export function approveRfqDraft(draftId: string, payload: ApproveRfqDraftPayload) {
  return apiPostBlob(`/api/quotation/rfq/drafts/${encodeURIComponent(draftId)}/approve`, payload);
}

export function rejectRfqDraft(draftId: string) {
  return apiPost<RfqDraftRecord>(`/api/quotation/rfq/drafts/${encodeURIComponent(draftId)}/reject`, {});
}

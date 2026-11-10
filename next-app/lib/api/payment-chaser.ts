import { apiGet, apiPost } from "./client";
import type {
  DisputeFlag,
  GenerateChaserDraftsResponse,
  PaymentChaserDraft,
  PaymentChaserDraftStatus,
} from "@/types/payment-chaser";

// MASTER TASK v4, Phase 2 — Payment Chaser. md/desk3 for generate/list,
// md-only for approve/reject/dispute-flag changes (server/src/routes/
// collectionIntelligence.routes.ts).

export function generateChaserDrafts() {
  return apiPost<GenerateChaserDraftsResponse>("/api/collection-intelligence/payment-chaser/generate");
}

export function getChaserDrafts(status?: PaymentChaserDraftStatus) {
  const query = status ? `?status=${status}` : "";
  return apiGet<{ drafts: PaymentChaserDraft[] }>(`/api/collection-intelligence/payment-chaser/drafts${query}`);
}

export function getChaserDraft(draftId: string) {
  return apiGet<PaymentChaserDraft>(`/api/collection-intelligence/payment-chaser/drafts/${encodeURIComponent(draftId)}`);
}

// TEST MODE only — approving only ever queues the chosen variant to the
// local TEST MODE outbox (agent_core/notifications/test_mode_outbox.py
// has no code path to a real sender).
export function approveChaserDraft(draftId: string, channel: "email" | "whatsapp", language: "en" | "hi") {
  return apiPost<PaymentChaserDraft>(`/api/collection-intelligence/payment-chaser/drafts/${encodeURIComponent(draftId)}/approve`, {
    channel,
    language,
  });
}

export function rejectChaserDraft(draftId: string) {
  return apiPost<PaymentChaserDraft>(`/api/collection-intelligence/payment-chaser/drafts/${encodeURIComponent(draftId)}/reject`, {});
}

export function setDisputeFlag(clientName: string, flagged: boolean, reason?: string) {
  return apiPost<DisputeFlag>("/api/collection-intelligence/payment-chaser/dispute-flag", {
    client_name: clientName,
    flagged,
    reason: reason ?? "",
  });
}

export function getDisputeFlags() {
  return apiGet<{ flags: DisputeFlag[] }>("/api/collection-intelligence/payment-chaser/dispute-flags");
}

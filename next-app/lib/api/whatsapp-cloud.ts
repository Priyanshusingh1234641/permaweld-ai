import { apiGet, apiPost } from "./client";
import type { WhatsAppCloudStatus, WhatsAppInboundMessage, WhatsAppOutboundDraft, WhatsAppOutboundDraftStatus } from "@/types/whatsapp-cloud";

// MASTER TASK v4, Phase 6 — WhatsApp Cloud API, md-only
// (server/src/routes/whatsappCloud.routes.ts).

export function getWhatsAppCloudStatus() {
  return apiGet<WhatsAppCloudStatus>("/api/whatsapp-cloud/status");
}

export function getWhatsAppInboundMessages() {
  return apiGet<{ messages: WhatsAppInboundMessage[] }>("/api/whatsapp-cloud/inbound");
}

export function queueWhatsAppOutboundDraft(templateName: string, toNumber: string, params: Record<string, string>) {
  return apiPost<WhatsAppOutboundDraft>("/api/whatsapp-cloud/outbound/queue", { template_name: templateName, to_number: toNumber, params });
}

export function getWhatsAppOutboundDrafts(status?: WhatsAppOutboundDraftStatus) {
  const query = status ? `?status=${status}` : "";
  return apiGet<{ drafts: WhatsAppOutboundDraft[] }>(`/api/whatsapp-cloud/outbound/drafts${query}`);
}

// Still gated by WHATSAPP_ENABLED + the kill switch server-side — in
// today's real configuration this always records a TEST MODE outbox
// entry, never a real send.
export function approveWhatsAppOutboundDraft(draftId: string) {
  return apiPost<WhatsAppOutboundDraft>(`/api/whatsapp-cloud/outbound/drafts/${encodeURIComponent(draftId)}/approve`, {});
}

export function rejectWhatsAppOutboundDraft(draftId: string) {
  return apiPost<WhatsAppOutboundDraft>(`/api/whatsapp-cloud/outbound/drafts/${encodeURIComponent(draftId)}/reject`, {});
}

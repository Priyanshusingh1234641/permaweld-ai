import { apiDelete, apiGet, apiPost } from "./client";
import type { GemKeyword, GemTenderLead } from "@/types/gem-extension";

// MASTER TASK v4, Phase 5 — GeM Chrome Extension. Keyword reads are
// public at the API layer (the extension's own content script fetches
// them directly); writes and leads are md/desk2 via the real JWT
// (server/src/routes/gemExtension.routes.ts).

export function getGemKeywords() {
  return apiGet<{ keywords: GemKeyword[] }>("/api/gem-extension/keywords");
}

export function addGemKeyword(keyword: string) {
  return apiPost<GemKeyword>("/api/gem-extension/keywords", { keyword });
}

export function removeGemKeyword(keyword: string) {
  return apiDelete<{ status: string }>(`/api/gem-extension/keywords/${encodeURIComponent(keyword)}`);
}

export function confirmGemKeyword(keyword: string, confirmed: boolean) {
  return apiPost<GemKeyword>(`/api/gem-extension/keywords/${encodeURIComponent(keyword)}/confirm`, { confirmed });
}

export function getGemLeads() {
  return apiGet<{ leads: GemTenderLead[] }>("/api/gem-extension/leads");
}

export function markGemLeadReviewed(leadId: string) {
  return apiPost<GemTenderLead>(`/api/gem-extension/leads/${encodeURIComponent(leadId)}/mark-reviewed`, {});
}

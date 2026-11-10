import { apiGet, apiPost, apiPostForm } from "./client";
import type { ChallanDraft, ChallanDraftStatus, ChallanStockDispatchEntry } from "@/types/challan";

// MASTER TASK v4, Phase 3 — Challan Vision OCR. md/desk1/desk2/desk3/
// desk4 (server/src/routes/docReader.routes.ts's requireChallanRole).

export function extractChallan(file: File) {
  const form = new FormData();
  form.append("file", file);
  return apiPostForm<ChallanDraft>("/api/doc-reader/extract-challan", form);
}

export function getChallanDrafts(status?: ChallanDraftStatus) {
  const query = status ? `?status=${status}` : "";
  return apiGet<{ drafts: ChallanDraft[] }>(`/api/doc-reader/challan-drafts${query}`);
}

export function getChallanDraft(draftId: string) {
  return apiGet<ChallanDraft>(`/api/doc-reader/challan-drafts/${encodeURIComponent(draftId)}`);
}

// A false-positive item can simply be left out of `entries` — only
// entries the human actually confirms get written to the real Stock
// Register, via the EXISTING stock-dispatch endpoint.
export function approveChallanDraft(draftId: string, entries: ChallanStockDispatchEntry[]) {
  return apiPost<ChallanDraft>(`/api/doc-reader/challan-drafts/${encodeURIComponent(draftId)}/approve`, { entries });
}

export function rejectChallanDraft(draftId: string) {
  return apiPost<ChallanDraft>(`/api/doc-reader/challan-drafts/${encodeURIComponent(draftId)}/reject`, {});
}

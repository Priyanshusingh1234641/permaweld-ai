import { apiGet, apiPost, apiPostForm } from "./client";
import type { TenderDraft, TenderDraftStatus, UpcomingTenderDeadline } from "@/types/tender-parser";
import type { TenderRecord } from "@/types/tender";

// MASTER TASK v4, Phase 4 — Tender Parser. md/desk2
// (server/src/routes/tender.routes.ts).

export function parseTenderPdf(file: File) {
  const form = new FormData();
  form.append("file", file);
  return apiPostForm<TenderDraft>("/api/tender/parse", form);
}

export function getTenderDrafts(status?: TenderDraftStatus) {
  const query = status ? `?status=${status}` : "";
  return apiGet<{ drafts: TenderDraft[] }>(`/api/tender/drafts${query}`);
}

export function getTenderDraft(draftId: string) {
  return apiGet<TenderDraft>(`/api/tender/drafts/${encodeURIComponent(draftId)}`);
}

// `entry` matches TenderRecord/SavedTenderEntry exactly — the EXISTING
// tender module's own save shape; only offer_no/client_name required.
export function approveTenderDraft(draftId: string, entry: Partial<TenderRecord> & { offer_no: string; client_name: string }) {
  return apiPost<TenderDraft>(`/api/tender/drafts/${encodeURIComponent(draftId)}/approve`, entry);
}

export function rejectTenderDraft(draftId: string) {
  return apiPost<TenderDraft>(`/api/tender/drafts/${encodeURIComponent(draftId)}/reject`, {});
}

export function getUpcomingTenderDeadlines() {
  return apiGet<{ upcoming: UpcomingTenderDeadline[] }>("/api/tender/deadlines/upcoming");
}

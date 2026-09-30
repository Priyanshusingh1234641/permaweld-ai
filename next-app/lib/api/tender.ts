import { apiDelete, apiGet, apiPost } from "./client";
import type { AwardedRecord, TenderOverview, TenderRecord } from "@/types/tender";

// Reuses the identical Express routes web/src/pages/Tender.tsx calls
// (server/src/routes/tender.routes.ts) — md/desk2-only on the backend.
export function getTenderYears() {
  return apiGet<{ years: string[] }>("/api/tender/years");
}

export function getTenderOverview(year?: string) {
  const qs = year ? `?year=${encodeURIComponent(year)}` : "";
  return apiGet<TenderOverview>(`/api/tender/overview${qs}`);
}

export function getTenderData(year?: string) {
  const qs = year ? `?year=${encodeURIComponent(year)}` : "";
  return apiGet<{ rows: Record<string, unknown>[] }>(`/api/tender/data${qs}`);
}

export function getTenderMeta() {
  return apiGet<{ states: string[]; next_offer_no: string }>("/api/tender/meta");
}

export function getSavedTenders() {
  return apiGet<{ rows: TenderRecord[] }>("/api/tender/saved");
}

export function saveTender(data: unknown) {
  return apiPost<{ status: string }>("/api/tender/saved", data);
}

export function deleteSavedTender(offerNo: string) {
  return apiDelete<{ status: string }>(`/api/tender/saved/${encodeURIComponent(offerNo)}`);
}

export function getAwardedTenders() {
  return apiGet<{ rows: AwardedRecord[] }>("/api/tender/awarded");
}

export function saveAwardedTender(data: AwardedRecord) {
  return apiPost<{ status: string }>("/api/tender/awarded", data);
}

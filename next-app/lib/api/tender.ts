import { apiDelete, apiGet, apiPost, apiPut } from "./client";
import type { AwardedLineItem, AwardedRecord, TenderOverview, TenderRecord } from "@/types/tender";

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

// state_codes lets the read-only "State Code" box fill itself in from the
// chosen state (Mani's 21 May email) instead of being typed by hand.
export interface TenderMeta {
  states: string[];
  state_codes: Record<string, string>;
  next_offer_no: string;
}

export function getTenderMeta() {
  return apiGet<TenderMeta>("/api/tender/meta");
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

export interface SaveAwardedResult {
  status: string;
  offer_no: string;
  replaced: boolean;
  // Which linked stores actually had their status pushed to "Awarded".
  // Empty means the offer number matched no quotation or tender — the UI
  // says so rather than claiming a link that does not exist.
  linked_status_updated: string[];
}

export function saveAwardedTender(data: AwardedRecord & { confirm_replace?: boolean }) {
  return apiPost<SaveAwardedResult>("/api/tender/awarded", data);
}

// The searchable Offer No. dropdown for the Awarded screen. Carries
// everything the form auto-fills plus already_awarded, so the warning
// appears before the user fills the form, not after they submit it.
export interface OfferOption {
  offer_no: string;
  source: "quotation" | "tender";
  client_name: string;
  address: string;
  city: string;
  state: string;
  gstin: string;
  date: string;
  value: number;
  category: string;
  // Whether the source record actually STATED a category, or whether
  // "Product" above is offer_options()'s fallback (9 of the real
  // quotations carry no category key - Q-007 among them). Optional so an
  // older cached response without the field is not a type error; the
  // form treats a missing flag as "stated", i.e. it stays silent.
  category_stated?: boolean;
  status: string;
  owner_role: string;
  already_awarded: boolean;
  // Awarded-autofill bug, 2026-12-14 (Mani). The dropdown comment above
  // said it "carries everything the form auto-fills" - it did not carry
  // the line items, so nothing could fill a single line, for EITHER
  // category. Always present (an empty array when the source has none),
  // so the form never has to guard for a missing key.
  items: AwardedLineItem[];
}

// Awarded-edit bug, 2026-12-14 (Mani). PUT, not POST: POST /awarded
// refuses an entry that already exists unless the caller is md AND
// passes confirm_replace, which is the REPLACE path ("this award is a
// different deal now"), not an ordinary correction. md + desk2 on the
// backend, the same pair the permissions matrix records as write.
export function updateAwardedTender(offerNo: string, data: AwardedRecord) {
  return apiPut<{ status: string; offer_no: string; updated: boolean }>(
    `/api/tender/awarded/${encodeURIComponent(offerNo)}`,
    data
  );
}

export function getOfferOptions() {
  return apiGet<{ options: OfferOption[] }>("/api/tender/offer-options");
}

export interface RecordChain {
  offer_no: string;
  quotation: OfferOption | null;
  awarded: AwardedRecord | null;
  invoices: Record<string, unknown>[];
  invoice_total: number;
  is_awarded: boolean;
  invoice_count: number;
}

export function getRecordChain(offerNo: string) {
  return apiGet<RecordChain>(`/api/tender/chain/${encodeURIComponent(offerNo)}`);
}

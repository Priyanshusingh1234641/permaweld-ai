import { apiDelete, apiGet, apiGetBlob, apiPost, apiPostBlob, apiPut, apiPutBlob } from "./client";
import type { QuotationClient, QuotationHistoryEntry, QuotationIntelligenceSummary, QuotationItem, QuotationStatus } from "@/types/quotation";

// Reuses the identical Express routes web/src/pages/Quotation.tsx calls
// (server/src/routes/quotation.routes.ts) — md/desk1/desk2 on the backend.
// PDF generation/download stays exactly the binary round-trip the Python
// service already produces; the frontend never builds a PDF itself.
export function getNextQuoteNumber() {
  return apiGet<{ quote_no: string; defaults: { terms: string[] } }>("/api/quotation/next-number");
}

export function getQuotationHistory() {
  return apiGet<{ quotes: QuotationHistoryEntry[] }>("/api/quotation/history");
}

// Smart Features Phase 5 — reuses the identical quote_log.json data
// GET /history already serves; not a second quotation store.
export function getQuotationIntelligenceSummary() {
  return apiGet<QuotationIntelligenceSummary>("/api/quotation/intelligence-summary");
}

export interface GenerateQuotationPayload {
  category: string;
  client: QuotationClient;
  items: QuotationItem[];
  add_pf: boolean;
  terms: string[];
  scope: string;
}

export function generateQuotation(payload: GenerateQuotationPayload) {
  return apiPostBlob("/api/quotation/generate", payload);
}

// Edit-in-place for a past quotation — same quote_no, no new history
// entry (server/src/routes/quotation.routes.ts PUT /:quoteNo). Distinct
// from generateQuotation, which always allocates the next quote number.
export function updateQuotation(quoteNo: string, payload: GenerateQuotationPayload) {
  return apiPutBlob(`/api/quotation/${encodeURIComponent(quoteNo)}`, payload);
}

export interface SaveQuotationResult {
  quote_no: string;
  status: QuotationStatus;
  grand_total: number;
}

// "Save Quotation" — no PDF, status "draft". More lenient than
// generateQuotation: the backend accepts an empty/unpriced items array
// since this is a work-in-progress save, not a document being issued.
export function saveNewQuotation(payload: GenerateQuotationPayload) {
  return apiPost<SaveQuotationResult>("/api/quotation/save", payload);
}

// "Save Changes" — edits an existing quotation's content without
// touching its PDF; same quote_no, status becomes/stays "draft".
export function saveExistingQuotation(quoteNo: string, payload: GenerateQuotationPayload) {
  return apiPut<SaveQuotationResult>(`/api/quotation/${encodeURIComponent(quoteNo)}/save`, payload);
}

export function downloadQuotation(quoteNo: string) {
  return apiGetBlob(`/api/quotation/download/${encodeURIComponent(quoteNo)}`);
}

export function deleteQuotation(quoteNo: string) {
  return apiDelete<{ status: string }>(`/api/quotation/${encodeURIComponent(quoteNo)}`);
}

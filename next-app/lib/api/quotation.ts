import { apiDelete, apiGet, apiGetBlob, apiPost, apiPostBlob, apiPut, apiPutBlob } from "./client";
import type { QuotationClient, QuotationHistoryEntry, QuotationIntelligenceSummary, QuotationItem, QuotationStatus } from "@/types/quotation";

// Reuses the identical Express routes web/src/pages/Quotation.tsx calls
// (server/src/routes/quotation.routes.ts) — md/desk1/desk2 on the backend.
// PDF generation/download stays exactly the binary round-trip the Python
// service already produces; the frontend never builds a PDF itself.
export interface NextQuoteNumber {
  quote_no: string;
  // The shape the backend expects the house series to look like, e.g.
  // "Q-<number>/MM/YYYY" — shown as a hint next to the editable number
  // field rather than hard-coded in the UI.
  pattern_hint: string;
  today: string;
  defaults: { terms: string[]; terms_service: string[] };
}

export function getNextQuoteNumber() {
  return apiGet<NextQuoteNumber>("/api/quotation/next-number");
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
  // Both editable on New and Edit (2026-12-02, tender desk — they enter
  // old quotations too). On a create, blank quote_no = "allocate the next
  // auto number"; on an edit, it is the number the quotation should
  // BECOME (the URL still carries the current one), and blank leaves it
  // alone. Same convention for quote_date (YYYY-MM-DD).
  quote_no?: string;
  quote_date?: string;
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
  date: string;
  status: QuotationStatus;
  grand_total: number;
  // Non-blocking: the quotation IS saved. Set only when the number does
  // not match the house pattern (the real log holds "Q-23", "001",
  // "QP-01" and worse, so an unusual shape can't be a hard error).
  number_warning: string | null;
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

import { apiDelete, apiGet, apiGetBlob, apiPostBlob } from "./client";
import type { QuotationClient, QuotationHistoryEntry, QuotationIntelligenceSummary, QuotationItem } from "@/types/quotation";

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

export function downloadQuotation(quoteNo: string) {
  return apiGetBlob(`/api/quotation/download/${encodeURIComponent(quoteNo)}`);
}

export function deleteQuotation(quoteNo: string) {
  return apiDelete<{ status: string }>(`/api/quotation/${encodeURIComponent(quoteNo)}`);
}

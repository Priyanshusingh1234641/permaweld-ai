import { apiGet, apiPost } from "./client";
import type { InvoiceAwarded, InvoiceItem, InvoiceRecord } from "@/types/invoices";

// Reuses the identical Express routes web/src/pages/Invoices.tsx calls
// (server/src/routes/invoices.routes.ts) — md/desk1 on the backend.
export function getNextInvoiceNumber() {
  return apiGet<{ invoice_no: string }>("/api/invoices/next-number");
}

export function getInvoiceAwarded() {
  return apiGet<{ rows: InvoiceAwarded[] }>("/api/invoices/awarded");
}

export function getInvoices() {
  return apiGet<{ invoices: InvoiceRecord[] }>("/api/invoices");
}

export interface CreateInvoicePayload {
  invoice_no: string;
  invoice_date: string;
  client_name: string;
  state: string;
  po_no: string;
  items: Pick<InvoiceItem, "desc" | "qty" | "unit" | "rate">[];
  gst_rate: number;
}

// Auto-deducts stock server-side — the frontend never touches stock
// quantities directly (Part 5: no duplicated backend business logic).
export function createInvoice(payload: CreateInvoicePayload) {
  return apiPost<{ grand_total: number }>("/api/invoices", payload);
}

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
  // MASTER TASK v3, Part 7 — duplicate-invoice guard. Omit/false to let a
  // real duplicate invoice_no be rejected (409); true only on an explicit
  // human confirmation to overwrite.
  confirm_duplicate?: boolean;
}

export interface CreateInvoiceResult {
  grand_total: number;
  // Present only when a confirmed duplicate overwrite skipped the
  // auto-deduction to avoid double-counting the same dispatch.
  stock_deduction_skipped?: boolean;
  stock_deduction_note?: string;
}

// Auto-deducts stock server-side — the frontend never touches stock
// quantities directly (Part 5: no duplicated backend business logic).
export function createInvoice(payload: CreateInvoicePayload) {
  return apiPost<CreateInvoiceResult>("/api/invoices", payload);
}

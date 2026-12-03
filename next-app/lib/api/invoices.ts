import { apiGet, apiPost, apiPut } from "./client";
import type { InvoiceAwarded, InvoiceItem, InvoiceRecord, PaymentStatus } from "@/types/invoices";

// Reuses the identical Express routes (server/src/routes/invoices.routes.ts).
// desk1 writes; desk2 and desk3 are read-only on the backend.

// States, GST state codes, the GST rate list and the payment statuses all
// come from the backend so none of them is hard-coded twice.
export interface InvoiceMeta {
  states: string[];
  state_codes: Record<string, string>;
  gst_rates: number[];
  default_gst_rate: number;
  payment_statuses: PaymentStatus[];
  today: string;
}

export function getInvoiceMeta() {
  return apiGet<InvoiceMeta>("/api/invoices/meta");
}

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
  address?: string;
  city?: string;
  pincode?: string;
  state: string;
  state_code?: string;
  client_gstin?: string;
  po_no: string;
  po_date?: string;
  type_of_supply?: string;
  offer_no?: string;
  items: Pick<InvoiceItem, "desc" | "hsn" | "qty" | "unit" | "rate">[];
  // "Apply GST" toggle (default ON) and the 0/5/12/18/28 rate.
  apply_gst?: boolean;
  gst_rate: number;
  payment_status?: PaymentStatus;
  paid_amount?: number;
  paid_date?: string;
  // MASTER TASK v3, Part 7 — duplicate-invoice guard. Omit/false to let a
  // real duplicate invoice_no be rejected (409); true only on an explicit
  // human confirmation to overwrite.
  confirm_duplicate?: boolean;
}

export interface CreateInvoiceResult extends InvoiceRecord {
  // Non-blocking: the invoice IS saved. Set when the GSTIN belongs to a
  // different state than the one billed — legitimate for a branch, so it
  // warns rather than refusing.
  gstin_warning?: string;
  // True only when stock was ACTUALLY deducted for this save. Urgent fix,
  // 2026-12-03: deduction is OFF by default (Tally is the real source of
  // truth for stock, and these invoices are also entered in Tally, so
  // deducting here too would double-count) — the frontend must build its
  // success message from this flag, never assume deduction happened.
  stock_deduction_applied: boolean;
  // Present only when a confirmed duplicate overwrite skipped deduction
  // to avoid double-counting the same dispatch — a different case from
  // stock_deduction_applied being false by default.
  stock_deduction_skipped?: boolean;
  stock_deduction_note?: string;
}

// Stock deduction is gated server-side and OFF by default — see
// stock_deduction_applied above. The frontend never touches stock
// quantities directly either way (Part 5: no duplicated backend
// business logic).
export function createInvoice(payload: CreateInvoicePayload) {
  return apiPost<CreateInvoiceResult>("/api/invoices", payload);
}

// Payment status is its own endpoint: it is the one field that changes
// after an invoice is issued, and resubmitting the whole invoice would
// re-run the duplicate guard against its own number.
export function updateInvoicePayment(
  invoiceNo: string,
  payload: { payment_status: PaymentStatus; paid_amount?: number; paid_date?: string }
) {
  return apiPut<InvoiceRecord>(`/api/invoices/${encodeURIComponent(invoiceNo)}/payment`, payload);
}

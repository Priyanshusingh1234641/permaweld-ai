// Sales Invoices — Mani's 21 May 2026 email, PART 4 (reworked 2026-12-03).
export interface InvoiceItem {
  desc: string;
  // Optional per Mani's email ("HSN/SAC (optional)").
  hsn?: string;
  qty: number;
  unit: string;
  rate: number;
  // Qty x Price, computed as you type. The backend recomputes it too and
  // never trusts this value — a client-sent total is how an invoice ends
  // up not adding up.
  total_price?: number;
  stock?: number;
}

export const INVOICE_UNIT_OPTIONS = ["Nos", "KG", "LITRE", "SET", "PACK", "MTR"];

export const emptyInvoiceItem = (): InvoiceItem => ({ desc: "", hsn: "", qty: 1, unit: "Nos", rate: 0 });

export type PaymentStatus = "Unpaid" | "Partly paid" | "Paid";
export const PAYMENT_STATUSES: PaymentStatus[] = ["Unpaid", "Partly paid", "Paid"];

// One Awarded entry, as the invoice screen's searchable picker sees it.
// Carries the client details the invoice auto-fills plus how much has
// already been invoiced against this award.
export interface InvoiceAwarded {
  offer_no: string;
  client_name?: string;
  address?: string;
  city?: string;
  state?: string;
  state_code?: string;
  client_gstin?: string;
  category?: string;
  type_of_supply?: string;
  po_no?: string;
  po_date?: string;
  awarded_value?: number;
  invoiced_count?: number;
  invoiced_total?: number;
}

export interface InvoiceRecord {
  invoice_no: string;
  invoice_date: string;
  client_name: string;
  address?: string;
  city?: string;
  pincode?: string;
  state?: string;
  state_code?: string;
  client_gstin?: string;
  po_no?: string;
  po_date?: string;
  type_of_supply?: string;
  offer_no?: string;
  items: InvoiceItem[];
  apply_gst?: boolean;
  gst_rate?: number;
  gst_type?: string;
  subtotal?: number;
  cgst_rate?: number;
  cgst_amount?: number;
  sgst_rate?: number;
  sgst_amount?: number;
  igst_rate?: number;
  igst_amount?: number;
  gst_amount?: number;
  grand_total: number;
  grand_total_in_words?: string;
  payment_status?: PaymentStatus;
  paid_amount?: number;
  paid_date?: string;
  created_by?: string;
  created_by_role?: string;
  created_at?: string;
  [key: string]: unknown;
}

// Mirrors web/src/pages/Invoices.tsx's local interfaces exactly.
export interface InvoiceItem {
  desc: string;
  qty: number;
  unit: string;
  rate: number;
  stock?: number;
}

export interface InvoiceAwarded {
  offer_no: string;
  client_name?: string;
  po_no?: string;
}

export interface InvoiceRecord {
  invoice_no: string;
  invoice_date: string;
  client_name: string;
  state?: string;
  po_no?: string;
  items: InvoiceItem[];
  subtotal?: number;
  gst_type?: string;
  gst_amount?: number;
  grand_total: number;
  [key: string]: unknown;
}

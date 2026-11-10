// Mirrors agent_core/stock_manager_reports/* return shapes exactly —
// MASTER TASK v3, Stock Manager Excel ingestion STEP 2.
import type { StockQuantityFreshness } from "./inventory";

export interface StockManagerDispatchLineItem {
  product_text: string;
  qty_text: string;
}

export interface StockManagerDispatchRow {
  inv_date: string;
  inv_no: string;
  customer: string;
  destination: string | null;
  product_raw: string;
  qty_raw: string;
  line_items: StockManagerDispatchLineItem[];
  needs_review: boolean;
  transporter: string | null;
  lr_no: string | null;
  dkt_date: string | null;
  delivery_date: string | null;
  remarks: string | null;
  tally_voucher_no: string;
  // Confirmed against REAL ingested Tally sales vouchers — never just
  // "the string was derivable" (see tally_link.py's own docstring).
  tally_link_confirmed: boolean;
}

export interface StockManagerDispatchResponse {
  rows: StockManagerDispatchRow[];
  count: number;
}

export interface StockManagerReportUploadResult {
  status: string;
  report_date: string;
  source_file_name: string;
  stock_item_count: number;
  stock_unresolved_count: number;
  dispatch_rows_in_report: number;
  dispatch_new: number;
  dispatch_updated: number;
  dispatch_unchanged: number;
  dispatch_needs_review: number;
  ingested_at: string;
}

export interface StockManagerLatestReportResponse {
  available: boolean;
  report: { report_date: string; source_file_name: string; uploaded_by: string | null; ingested_at: string; item_count: number } | null;
  freshness: StockQuantityFreshness;
}

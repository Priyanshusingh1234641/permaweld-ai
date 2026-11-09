// Phase 98 — Stock module -> Sales tab -> "Import Sales/Dispatch Excel".
// Mirrors fastapi_service/services/sales_excel_import.py's real return
// shapes exactly (build_preview()/commit_import()) — nothing here is
// fabricated or guessed at the frontend layer.

// "skipped" covers both a repeated header row (printed again at the start
// of every month section in the real "Billing & Dispatch" workbook) and a
// blank/month-label separator row — neither is a data error, so neither
// is "rejected"; see fastapi_service/services/sales_excel_import.py's own
// _is_header_repeat_row()/_is_dispatch_separator_row().
export type SalesImportRowStatus = "new" | "duplicate" | "conflict" | "rejected" | "skipped";

export interface SalesImportRowData {
  date: string;
  client_name: string;
  product: string;
  // Generic (Tally-style) sales-register rows always have both; the real
  // "Billing & Dispatch" workbook format has no rate column at all and a
  // free-text Qty column, so both can genuinely be null/absent here — see
  // the optional dispatch-only fields below, never a fabricated 0.
  quantity: number | null;
  rate: number | null;
  voucher_no: string;
  state: string;
  salesperson: string;
  narration: string;
  // Present only for "Billing & Dispatch" format rows (sheet.kind ===
  // "billing_dispatch") — preserves everything that format's schema
  // actually has beyond the generic shape above.
  quantity_display?: string;
  quantity_ambiguous?: boolean;
  rate_flagged_for_review?: boolean;
  place_of_delivery?: string;
  courier?: string;
  docket_no?: string;
  docket_date?: string | null;
  delivery_date?: string | null;
  remarks?: string;
}

export interface SalesImportRow {
  row_number: number;
  status: SalesImportRowStatus;
  reasons: string[];
  data: SalesImportRowData | null;
}

export interface SalesImportSheet {
  sheet_name: string;
  headers: string[];
  mapping_ok: boolean;
  mapping?: Record<string, string>;
  missing_required?: string[];
  ambiguous?: Record<string, string[]>;
  rows: SalesImportRow[];
  row_count?: number;
  // "billing_dispatch" for the real workbook's Billing & Dispatch sheet;
  // absent/"generic" for the original Tally-style sales-register format.
  kind?: "generic" | "billing_dispatch";
  // The real workbook's "Stock" sheet (manually maintained Balance
  // column) — present and true only for that sheet, which is never read
  // as sales/dispatch data at all; mapping_ok is true but rows is always
  // empty for it.
  excluded?: boolean;
  excluded_reason?: string;
}

export interface SalesImportTotals {
  total_rows: number;
  new: number;
  duplicate: number;
  conflict: number;
  rejected: number;
  // Optional for backward compatibility with any cached/older response
  // shape — always present on a fresh server response.
  skipped?: number;
}

export interface SalesImportPreview {
  sheets: SalesImportSheet[];
  totals: SalesImportTotals;
}

export interface SalesImportSummary {
  total_rows: number;
  new_inserted: number;
  duplicates_skipped: number;
  conflicts: number;
  rejected: number;
  // Separator/repeated-header rows from the "Billing & Dispatch" format —
  // never a data error, so counted apart from "rejected". Optional for
  // backward compatibility; always present on a fresh server response.
  skipped?: number;
  // Confirmed Dispatch Stock Ledger (business rule, approved): a sales
  // import row alone is NEVER a confirmed physical dispatch and never
  // posts to calculated stock by itself (see fastapi_service/services/
  // dispatch_ledger.py). This counts review-state candidates created in
  // that separate ledger, pending an explicit confirm action — NOT stock
  // actually posted.
  dispatch_candidates_created: number;
}

export interface SalesImportCommitResult {
  summary: SalesImportSummary;
  sheets: SalesImportSheet[];
}

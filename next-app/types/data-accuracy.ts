// Mirrors fastapi_service/routers/data_accuracy.py + agent_core/data_accuracy/service.py
// (MASTER TASK v3, Part 2).

export type ReconciliationStatus = "MATCHED" | "DISCREPANCY DETECTED" | "DATA NOT AVAILABLE";

export interface SalesMonthRow {
  month: string;
  app_total: number | null;
  tally_total: number | null;
  difference?: number;
  status: ReconciliationStatus;
  note?: string;
}

export interface SalesCheck {
  status: string;
  note?: string;
  reason?: string;
  months_checked?: number;
  matched_count?: number;
  discrepancy_count?: number;
  gst_fallback_voucher_count?: number;
  months?: SalesMonthRow[];
}

export interface OutstandingFigure {
  source: string;
  total: number | null;
  bill_count?: number;
  error?: string;
}

export interface OutstandingCheck {
  status: string;
  note?: string;
  figures?: Record<string, OutstandingFigure>;
}

export interface StockMismatchRow {
  product: string;
  tally_name: string;
  app_quantity: number;
  tally_quantity: number;
  difference: number;
  status: ReconciliationStatus;
}

export interface StockCheck {
  status: string;
  note?: string;
  reason?: string;
  products_checked?: number;
  matched_count?: number;
  discrepancy_count?: number;
  unmatched_count?: number;
  discrepancies?: StockMismatchRow[];
}

export interface DispatchInvoiceRisk {
  status: string;
  risk: string;
  real_world_impact_so_far: string;
  invoice_count: number;
  duplicate_invoice_nos_found: string[];
  auto_deducted_stock_entries: number;
  proposed_fix: string;
}

export interface DataAccuracyFinding {
  id?: string;
  type: string;
  severity: "low" | "medium" | "high" | "critical";
  message: string;
}

// MASTER TASK v3 — company-targeting fix. The one live Tally check on
// this page; every other section reads from the historical/analytics
// store, not live.
export interface TallyConnectionCheck {
  status: "OK" | "COMPANY_MISMATCH" | "NOT_CONFIGURED" | "TALLY_UNAVAILABLE";
  configured_company?: string | null;
  actual_company?: string | null;
  message?: string;
}

export interface DataAccuracyReport {
  status: string;
  risk_level: "low" | "medium" | "high" | "critical";
  summary: string;
  findings: DataAccuracyFinding[];
  errors: string[];
  checked_at: string;
  tally_connection: TallyConnectionCheck;
  sales: SalesCheck;
  outstanding: OutstandingCheck;
  stock: StockCheck;
  dispatch_invoice_risk: DispatchInvoiceRisk;
}

export interface AnalyticsStoreTableResult {
  row_count: number;
  source: string | null;
  updated_at: string | null;
  error?: string;
}

export interface AnalyticsStoreRebuildResult {
  status: string;
  rebuilt_at: string;
  db_path: string;
  tables: Record<string, AnalyticsStoreTableResult>;
  errors: string[];
}

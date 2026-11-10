// Mirrors utils/stock_loader.py's get_stock_summary()/get_dispatch_df()
// return shapes exactly, field-for-field.

export interface StockSubCategory {
  count: number;
  balance: number;
}

export interface StockCategorySummary {
  count: number;
  total_bal: number;
  out_of_stock: number;
  sub_categories: Record<string, StockSubCategory>;
}

// Mirrors agent_core/stock_manager_reports/freshness.py's
// compute_freshness()/no_report_freshness() return shape exactly.
export interface StockQuantityFreshness {
  report_date: string | null;
  ingested_at: string | null;
  age_hours: number | null;
  status: "ok" | "amber" | "red" | "unavailable";
  label: string;
}

export interface StockSummary {
  total_products: number;
  // Owner decision 2026-11-05 — now sourced from Tally's own Stock
  // Summary report (see value_source below); the "always 0" era this
  // comment used to describe ended that date.
  total_value: number;
  low_stock: number;
  out_of_stock: number;
  categories: Record<string, StockCategorySummary>;
  // MASTER TASK v3, Stock Manager Excel ingestion STEP 2 — which source
  // get_stock_summary() actually used for CURRENT STOCK QUANTITY this
  // call: "stock_manager_report" (the normal case once the stock
  // manager's daily Excel report has been received at least once),
  // "tally_stock_item_current" or "archived_excel_register" (bootstrap
  // fallbacks, only before any report has ever arrived).
  quantity_source?: "stock_manager_report" | "tally_stock_item_current" | "archived_excel_register";
  quantity_freshness?: StockQuantityFreshness;
}

// One real dispatch/delivery event, parsed from the stock workbook's own
// "Billing & Dispatch" sheet (utils/stock_loader.py::_parse_dispatch_sheet()) —
// genuine per-event movement data, not a heuristic or a snapshot column.
// A blank delivery_date/remarks means the shipment has not been marked
// delivered yet, not missing data.
export interface DispatchLogRow {
  sl_no: number;
  inv_date: string | null;
  inv_no: string;
  customer: string;
  delivery_place: string;
  product: string;
  qty: number;
  qty_display: string;
  courier: string;
  dkt_no: string;
  dkt_date: string;
  delivery_date: string | null;
  remarks: string | null;
  sheet_name: string;
}

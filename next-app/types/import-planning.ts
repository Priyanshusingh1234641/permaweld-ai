// Mirrors import_planning.py's functions exactly. Every function in this
// module (unlike utils/stock_loader.py's live Excel-based /api/stock/*
// endpoints) reads the SQLite `stock` table (data/permaweld.db), a
// separate, periodically-imported snapshot confirmed STALE this session
// (all 120 rows share one bulk-import timestamp, 2026-05-19, ~108 days
// old as of this batch) — see BATCH4_COMPLETION_REPORT.md's Data
// Authority section. `source_last_updated` is real-time-queried on every
// response (import_planning.py::get_stock_table_last_updated()), added
// this batch specifically so this staleness is never silently presented
// as current.

export interface VelocityRow {
  product_name: string;
  category: string;
  closing_bal: number;
  rate: number;
  value: number;
  value_share: number;
  // HEURISTIC, not real sales velocity — a quartile bucket of STOCK
  // VALUE (pd.qcut on `value`), computed in import_planning.py's
  // get_sales_velocity(). A product can show "Very Fast" here purely
  // because it is expensive, regardless of how quickly it actually
  // sells. Never rename this field to imply real movement — the actual
  // real per-event movement data is DispatchLogRow (Stock Movement page).
  velocity_score: "Slow" | "Medium" | "Fast" | "Very Fast";
  // ESTIMATED — assumes a flat 10% of stock value is consumed monthly;
  // not derived from any real sales/dispatch history.
  monthly_consumption: number;
  days_remaining: number;
}

export interface StockAgingRow {
  product_name: string;
  category: string;
  closing_bal: number;
  rate: number;
  value: number;
  status: "Dead/Zero Stock" | "Critical Low" | "High Value" | "Medium Value" | "Low Value";
  reorder: boolean;
  priority: "HIGH" | "MEDIUM" | "LOW";
}

export interface ImportPlanRow {
  product_name: string;
  category: string;
  closing_bal: number;
  priority: "HIGH" | "MEDIUM" | "LOW";
  suggested_qty: number;
  est_cost_inr: number;
  est_cost_usd: number;
  budget_allocation: string;
  status: string;
  [key: string]: unknown;
}

export interface CapitalProductAllocation {
  product_name: string;
  category: string;
  closing_bal: number;
  priority_score: number;
  allocation_pct: number;
  allocated_inr: number;
  allocated_usd: number;
  units_possible: number;
  [key: string]: unknown;
}

export interface CapitalCategorySummary {
  category: string;
  total_allocated: number;
  products: number;
  avg_score: number;
}

export interface CapitalAllocationData {
  product_allocation: CapitalProductAllocation[];
  category_summary: CapitalCategorySummary[];
  total_capital: number;
  usd_rate: number;
  budget_usd: number;
  source_last_updated: string | null;
  error?: string;
}

export interface FxImpactRow {
  product: string;
  category: string;
  [scenarioKey: string]: string | number;
}

export interface RowsWithFreshness<T> {
  rows: T[];
  source_last_updated: string | null;
}

// Mirrors web/src/pages/Tally.tsx's per-tab response shapes exactly —
// each backed by a real fastapi_service Tally endpoint, sourced from
// Excel exports the user pulls from TallyPrime (tally_sales.xlsx,
// tally_stock.xlsx, tally_outstanding.xlsx, tally_purchases.xlsx).

export interface TallyOverview {
  health: { score: number; status: string; alerts: string[] };
  working_capital: Record<string, number>;
  sales_summary: { total_revenue: number; total_clients: number; total_transactions: number };
  stock_summary: { total_products: number; oos_count: number };
  outstanding_summary: { total_outstanding: number; overdue_count: number };
  files: Record<string, boolean>;
}

export interface TallySales {
  total_revenue: number;
  total_clients: number;
  total_transactions: number;
  top_clients: { client: string; revenue: number }[];
  monthly: { month: string; revenue: number }[];
}

export interface TallyStock {
  total_products: number;
  oos_count: number;
  low_stock_count: number;
}

export interface TallyOutstanding {
  total_outstanding: number;
  total_bills: number;
  overdue_count: number;
  critical_count: number;
  top_outstanding: { client: string; amount: number }[];
  ageing: { bucket: string; count: number }[];
}

export interface TallyPurchases {
  total_purchases?: number;
  total_bills?: number;
  unique_vendors?: number;
  top_vendors?: { vendor: string; purchase: number }[];
}

export interface TallyFxSimulation {
  error?: string;
  cost_increase_inr?: number;
  margin_squeeze_pct?: number;
  recommendation?: string;
}

export interface TallyAnalytics {
  working_capital: Record<string, number>;
  slow_movers: Record<string, unknown>[];
  fx_simulation: TallyFxSimulation;
}

export interface TallyQuickQuestions {
  questions: string[];
}

// TallyConnect — live HTTP connection to TallyPrime's own built-in
// server, distinct from the Excel-export-based Tally tabs above.
export interface TallyConnectStatus {
  connected: boolean;
  config: { host: string; port: number };
  company_name: string | null;
}

export interface TallyConnectFetchResult {
  rows?: unknown[];
}

// Tally AI Agent — native Tally intelligence inside Permaweld AI. All
// backed by agent_core.tally_history / agent_core.tally_intelligence,
// reading the SAME isolated historical store the ingestion job below
// writes to.
export interface TallyIngestionStatus {
  schedule: string;
  status: {
    lastRun: string | null;
    lastSuccess: string | null;
    lastFailure: string | null;
    lastResult: "success" | "partial_error" | "unavailable" | "error" | null;
    lastError?: string;
    recordsFetched?: number;
    recordsAdded?: number;
    duplicatesSkipped?: number;
  };
}

export type TallyDataQualityStatus = "AVAILABLE" | "LIMITED" | "NOT_AVAILABLE";

export interface TallyDataQualityCategory {
  label: string;
  status: TallyDataQualityStatus;
  real_record_count: number;
  reason: string;
}

export interface TallyDataQuality {
  categories: Record<string, TallyDataQualityCategory>;
  counts_by_status: Record<TallyDataQualityStatus, number>;
}

export interface TallyBusinessSummary {
  status: "OBSERVED" | "NOT_AVAILABLE";
  record_counts: Record<string, number>;
  total_records: number;
  last_sync_at: string | null;
  sync_run_count: number;
  observed_canonical_customers: number;
  earliest_transaction_date: string | null;
  latest_transaction_date: string | null;
}

export interface TallyAgentQueryResult {
  question: string;
  intent: string;
  role: string;
  canonical_customer_id: string | null;
  // Concise, business-friendly text built ONLY from the real fields in
  // `result` below — never a separate AI-generated claim.
  answer: string;
  // Real, grounded, intent-specific structured data — status is always one
  // of OBSERVED / NOT_AVAILABLE / INSUFFICIENT_DATA / NEEDS_CUSTOMER /
  // NOT_FOUND / UNRECOGNIZED / LIMITED — never a fabricated number.
  result: Record<string, unknown> & { status: string; reason?: string };
}

// Live Sync — loads Tally Excel exports into the local SQLite database
// and generates freshness alerts.
export interface LiveSyncTodaySummary {
  today_revenue: number;
  today_txns: number;
  total_outstanding: number;
  usd_inr: number;
}

export interface LiveSyncFileStatus {
  exists: boolean;
  fresh: boolean;
  age_hrs: number;
}

export interface LiveSyncAlert {
  priority: string;
  message: string;
}

export interface LiveSyncStatus {
  alerts: LiveSyncAlert[];
  critical_count: number;
  high_count: number;
  sync_status: { files: Record<string, LiveSyncFileStatus> };
  last_sync: string;
}

export interface LiveSyncResult {
  status: "success" | "error";
  error?: string;
}

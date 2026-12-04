// Batch 2 (2026-12-02) — retired the old data/tally_exports/*.xlsx
// pipeline as this page's source. Every endpoint below is now backed by
// the real, Tally-synced store (agent_core.tally_history /
// agent_core.analytics_store) — see fastapi_service/routers/tally.py's
// own per-endpoint comments for exactly which real loader replaced
// which Excel one. A figure that isn't synced yet is `null`, never a
// fabricated 0 — MetricCard already renders `null` as "Not available".

export interface TallyWorkingCapital {
  period?: { from: string; to: string };
  revenue: number | null;
  purchases: number | null;
  receivables: number | null;
  stock_value: number | null;
  dso_days: number | null;
  days_inventory: number | null;
  gross_margin_est: number | null;
  purchase_ratio_pct: number | null;
  net_working_capital: number | null;
  cash_conversion_cycle: number | null;
}

export interface TallyHealth {
  score: number;
  status: "Healthy" | "Watch" | "Caution" | "Critical";
  alerts: string[];
  as_of: string | null;
  stale: boolean;
  staleness_days: number | null;
}

export interface TallyOverview {
  health: TallyHealth;
  working_capital: TallyWorkingCapital;
  sales_summary: { total_revenue: number | null; total_transactions: number; total_clients: number | null } | null;
  stock_summary: TallyStock | null;
  outstanding_summary: { status?: string; total_outstanding: number | null; critical_clients: number | null; high_risk_clients: number | null; total_clients: number | null } | null;
  as_of: string | null;
  period?: { from: string | null; to: string | null };
}

export interface TallySales {
  total_revenue: number | null;
  total_clients: number | null;
  total_transactions: number;
  top_clients: { client: string; revenue: number }[];
  monthly: { month: string; revenue: number }[];
  period?: { from: string | null; to: string | null };
}

export interface TallyStock {
  total_products: number;
  physical_product_count?: number;
  service_item_count?: number;
  total_value: number;
  out_of_stock: number;
  low_stock: number;
  categories?: Record<string, { count: number; total_bal: number; out_of_stock: number }>;
}

export interface TallyOutstanding {
  total_outstanding: number | null;
  total_clients: number | null;
  critical_count: number | null;
  high_risk_count: number | null;
  top_outstanding: { client: string; amount: number }[];
  ageing: { bucket: string; amount: number }[];
}

export interface TallyPurchases {
  period?: { from: string; to: string };
  total_purchases: number | null;
  total_vendors: number | null;
  top_vendors: { vendor: string; amount: number }[];
  monthly: { month: string; amount: number }[];
}

export interface TallyAnalytics {
  working_capital: TallyWorkingCapital;
  slow_movers: Record<string, unknown>[] | null;
  fx_simulation: Record<string, unknown> | null;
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

// Live Sync ("Sync" page) — Batch 2: "Run Sync Now" triggers the real
// tallyIngestion/stockMasterSync jobs (agent_core.tally_history) plus a
// real analytics-store rebuild; status/alerts read the real synced
// store. See fastapi_service/routers/live_sync.py's own module
// docstring for what this replaced.
export interface LiveSyncTodaySummary {
  today_revenue: number | null;
  today_txns: number | null;
  today_customers: number | null;
  recent_sales: { date: string; client_name: string; gross_total: number }[];
  total_outstanding: number | null;
  usd_inr: number | null;
}

export interface LiveSyncAlert {
  type: string;
  priority: string;
  message: string;
  action?: string;
}

export interface LiveSyncStatus {
  alerts: LiveSyncAlert[];
  critical_count: number;
  high_count: number;
  sync_status: { jobs: Record<string, { status: string; completed_at: string | null; result?: Record<string, unknown> }> };
  last_sync: string;
  as_of: string | null;
}

export interface LiveSyncResult {
  status: "success" | "error";
  tally_ingestion?: Record<string, unknown>;
  stock_master_sync?: Record<string, unknown>;
  // Added 2026-12-04 (TASK BATCH item 1 follow-up) — run_master_sync()
  // (ledgers/groups/stock items/etc.) now also runs as part of "Run Sync
  // Now", not just on its own daily schedule.
  master_data_sync?: Record<string, unknown>;
  analytics_rebuild?: Record<string, unknown>;
  error?: string;
}

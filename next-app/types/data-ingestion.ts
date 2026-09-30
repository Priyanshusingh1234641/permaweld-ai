// Phase 55 — types for the Continuous Business Data Ingestion & Freshness
// API (fastapi_service/services/data_ingestion.py,
// agent_core/data_ingestion/freshness.py).

export type SourceFreshnessStatus = "FRESH" | "STALE" | "NOT_AVAILABLE" | "FAILED" | "NEVER_SYNCED";

export interface DataSourceStatus {
  source_id: string;
  display_name: string;
  path: string;
  last_hash: string | null;
  last_successful_hash: string | null;
  last_checked_at: string | null;
  last_successful_refresh_at: string | null;
  last_change_detected_at: string | null;
  last_record_count: number | null;
  status: SourceFreshnessStatus;
  last_error: string | null;
  population_linked: boolean;
  // Phase 56 — true when this source also drives the legacy smart_accounts.py
  // cache (P&L/GST/Salary/Outstanding/Working-Capital/Cashflow pages),
  // which is now kept in sync too — see PHASE56_CACHE_CONSISTENCY_REPORT.md.
  accounts_cache_linked: boolean;
  // Present only on a refresh response for a source that actually changed.
  newly_changed?: boolean;
  population_result?: {
    combined_counts: { verified: number; match_review_required: number; conflict: number; unmatched: number };
    newly_created_canonical_customers: number;
  } | { error: string };
}

export interface DataIngestionStatusResponse {
  sources: DataSourceStatus[];
}

export interface DataIngestionRefreshAllResponse {
  sources: DataSourceStatus[];
  changed_count: number;
  failed_count: number;
  not_available_count: number;
}

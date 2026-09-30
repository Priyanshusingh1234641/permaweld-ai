// Mirrors fastapi_service/routers/daily_snapshot.py + agent_core/snapshots/*
// (Smart Features Phase 2). Every section can independently be
// DATA_NOT_AVAILABLE — never assume a field is present.

export interface SnapshotSalesSection {
  status?: "DATA_NOT_AVAILABLE";
  data_quality?: "real";
  source?: string;
  most_recent_recorded_date?: string;
  most_recent_recorded_revenue?: number;
  most_recent_recorded_transaction_count?: number;
  is_today?: boolean;
  freshness_warning?: string | null;
}

export interface SnapshotOutstandingSection {
  status?: "DATA_NOT_AVAILABLE";
  data_quality?: "real";
  source?: string;
  total_outstanding?: number;
  overdue_count?: number;
}

export interface SnapshotInventorySection {
  status?: "DATA_NOT_AVAILABLE";
  data_quality?: "real";
  source?: string;
  total_products?: number;
  low_stock?: number;
  out_of_stock?: number;
}

export interface DailySnapshot {
  snapshot_date: string;
  captured_at: string;
  created_at: string;
  updated_at: string;
  sales: SnapshotSalesSection;
  outstanding: SnapshotOutstandingSection;
  inventory: SnapshotInventorySection;
  metadata: {
    triggered_by: string;
    captured_by_role: string;
    agent_errors: string[];
  };
}

export interface SnapshotListResponse {
  count: number;
  snapshots: DailySnapshot[];
}

export interface MetricComparison {
  status: "AVAILABLE" | "DATA_NOT_AVAILABLE";
  current_value?: number;
  previous_value?: number;
  absolute_change?: number;
  percentage_change?: number | null;
  previous_snapshot_date?: string;
  reason?: string;
}

export interface DailyComparison {
  status: "AVAILABLE" | "DATA_NOT_AVAILABLE";
  reason?: string;
  latest_snapshot_date: string | null;
  previous_snapshot_date: string | null;
  comparisons: {
    outstanding: MetricComparison;
    sales: MetricComparison;
    low_stock: MetricComparison;
    out_of_stock: MetricComparison;
  };
}

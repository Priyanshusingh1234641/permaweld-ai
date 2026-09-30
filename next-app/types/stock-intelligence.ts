// Mirrors fastapi_service/routers/stock_intelligence.py +
// agent_core/stock_intelligence/* (Smart Features Phase 4).

export type StockStatus = "HEALTHY" | "LOW STOCK" | "CRITICAL STOCK" | "DATA UNAVAILABLE";
export type MovementClassification = "FAST MOVING" | "NORMAL" | "NO RECENT MOVEMENT" | "DATA NOT AVAILABLE";

export interface StockProductRow {
  product: string;
  category: string | null;
  unit: string | null;
  current_stock: number | null;
  opening_stock: number | null;
  verified_dispatched_qty: number | null;
  stock_status: StockStatus;
  movement_classification: MovementClassification;
  data_source: {
    current_stock: string;
    opening_stock: string;
    dispatched_qty: string;
  };
}

export interface StockAlert {
  type: string;
  severity: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  source: string;
  timestamp: string;
  explanation: string;
}

export interface StockHealthSummary {
  total_products: number;
  healthy_products: number;
  low_stock_products: number;
  critical_stock_products: number;
  data_unavailable_products: number;
  fast_moving_products: number;
  no_recent_movement_products: number;
  data_quality: "HIGH" | "MEDIUM" | "LOW";
  data_quality_reason: string;
}

export interface StockReconciliationRow {
  product: string;
  expected_stock: number;
  actual_current_stock: number;
  difference: number;
  status: "MATCHED" | "DISCREPANCY DETECTED";
  source_used: string;
  data_quality: string;
}

export interface StockReconciliation {
  data_quality: string;
  note: string;
  products_checked: number;
  matched_count: number;
  discrepancy_count: number;
  unavailable_for_check_count: number;
  discrepancies: StockReconciliationRow[];
}

// Phase 3's InventoryAgent, already-implemented and already-tested — Phase 12
// wired it into this live response (it was computed but discarded before).
// READ-ONLY: a candidate list, never a purchase order, never auto-created.
export interface StockReorderRecommendations {
  status?: "DATA_NOT_AVAILABLE";
  data_quality?: "derived";
  definition?: string;
  strong_candidates?: string[];
  weak_candidates?: string[];
}

export interface StockIntelligenceCurrent {
  status: string;
  inventory_agent_result: {
    status: string;
    data: Record<string, unknown>;
    findings: unknown[];
    risk_level: string;
  };
  health_summary: StockHealthSummary;
  products: StockProductRow[];
  reconciliation: StockReconciliation;
  reorder_recommendations: StockReorderRecommendations;
  alerts: StockAlert[];
  data_authority_note: string;
}

export interface StockMetricComparison {
  status: "AVAILABLE" | "DATA_NOT_AVAILABLE";
  current_value?: number;
  previous_value?: number;
  absolute_change?: number;
  percentage_change?: number | null;
  previous_snapshot_date?: string;
}

export interface StockProductChange {
  product: string;
  previous_stock: number;
  current_stock: number;
  change: number;
}

// Phase 12, Part 4 — Dispatch Consumption Trends. Mirrors
// agent_core/stock_intelligence/dispatch_trends.py exactly. A fixed
// historical window (the Dispatch Log is not continuously updated) —
// never presented as a live/current trend.
export interface DispatchWeeklyTotal {
  week_starting: string;
  total_qty: number;
}

export interface DispatchProductTrend {
  product: string;
  status?: "DATA_NOT_AVAILABLE";
  reason?: string;
  data_quality?: "real";
  trend?: "INCREASING" | "DECREASING" | "STEADY";
  earlier_half_qty?: number;
  recent_half_qty?: number;
  distinct_dispatch_dates?: number;
}

export interface DispatchConsumptionTrends {
  status?: "DATA_NOT_AVAILABLE";
  reason?: string;
  data_quality?: "real";
  coverage_note?: string;
  trend_classification_rule?: string;
  weekly_totals?: DispatchWeeklyTotal[];
  products?: DispatchProductTrend[];
}

export interface StockComparisonResponse {
  latest_snapshot_date: string | null;
  previous_snapshot_date: string | null;
  aggregate: {
    low_stock: StockMetricComparison;
    out_of_stock: StockMetricComparison;
  };
  per_product: {
    status: "AVAILABLE" | "DATA_NOT_AVAILABLE";
    reason: string | null;
    products_increased_count: number;
    products_decreased_count: number;
    major_changes: StockProductChange[];
  };
}

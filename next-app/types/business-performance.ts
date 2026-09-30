// Mirrors fastapi_service/routers/business_performance.py +
// fastapi_service/services/business_performance_service.py (Phase 60).

export interface RevenueComparison {
  latest_period: string;
  latest_revenue: number;
  previous_period: string;
  previous_revenue: number;
  change_pct: number | null;
  caveat?: string;
  all_years?: Record<string, number>;
}

export interface ProductTrendRow {
  product: string;
  trend: "INCREASING" | "DECREASING" | "STEADY";
  [key: string]: unknown; // revenue_<year> fields, dynamic year keys
}

export interface ProductTrends {
  compared_years?: { from: string; to: string };
  excluded_still_accumulating_years?: string[];
  coverage_note?: string;
  trend_classification_rule?: string;
  products?: ProductTrendRow[];
}

export interface SalesPeriodComparison {
  status: "AVAILABLE" | "DATA_NOT_AVAILABLE" | "UNAUTHORIZED";
  reason?: string;
  freshness_warning?: string | null;
  date_range?: { from: string | null; to: string | null };
  revenue_comparison?: RevenueComparison | null;
  product_trends?: ProductTrends;
  compared_years?: { from: string; to: string };
  data_quality?: string;
}

export interface CustomerDriverRow {
  client: string;
  revenue_previous_period: number;
  revenue_latest_period: number;
  change_amount: number;
  change_pct: number | null;
  source_reference: string;
}

export interface ProductDriverRow {
  product: string;
  revenue_previous_period: number | null;
  revenue_latest_period: number | null;
  change_amount: number;
  trend: string;
  source_reference: string;
}

export interface DriverAnalysis {
  status: "AVAILABLE" | "DATA_NOT_AVAILABLE" | "UNAUTHORIZED";
  reason?: string;
  compared_years?: { from: string; to: string };
  coverage_note?: string;
  total_revenue_change?: number;
  top_customer_drivers?: CustomerDriverRow[];
  top_product_drivers?: ProductDriverRow[];
  correlation_disclaimer?: string;
  evidence_note?: string;
}

export interface QuotationPipelineSummary {
  generated_for_date: string;
  total_active: number;
  pending: number;
  nearing_expiry: number;
  expired_unresolved: number;
  accepted_awaiting_conversion: number;
  converted: number;
}

export interface CollectionStatusSummary {
  number_of_customers_with_outstanding: number | null;
  open_collection_tasks: number;
}

export interface StockPositionSummary {
  status?: string;
  alert_count: number;
}

export interface GrossMarginSummary {
  status: "ESTIMATED" | "NOT_AVAILABLE";
  display_value: string;
  gross_profit?: number;
  gp_margin_pct?: number;
  caveat?: string;
  reason?: string;
}

export interface BusinessPerformanceOverview {
  generated_at: string;
  sales: SalesPeriodComparison;
  drivers: DriverAnalysis;
  quotation_pipeline: QuotationPipelineSummary;
  collection_status: CollectionStatusSummary;
  stock_position: StockPositionSummary;
  gross_margin: GrossMarginSummary;
  freshness: Record<string, string>;
  limitations: string[];
  data_authority_note: string;
}

export type PerformanceTaskStatus = "PENDING" | "COMPLETED" | "POSTPONED" | "CANCELLED";
export type PerformanceTaskPriority = "LOW" | "MEDIUM" | "HIGH";

export interface PerformanceTask {
  task_id: string;
  customer_name: string; // subject (customer OR product name)
  assigned_to: string;
  due_date: string;
  priority: PerformanceTaskPriority;
  reason: string;
  notes: string;
  status: PerformanceTaskStatus;
  task_type: "performance";
  related_reference: string | null;
  related_amount: number | null;
  created_by: string;
  created_at: string;
  updated_at: string;
  history: Array<Record<string, unknown>>;
}

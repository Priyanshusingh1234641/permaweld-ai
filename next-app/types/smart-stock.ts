// Mirrors agent_core/stock_intelligence/smart_stock_calculator.py +
// stock_alert_notifier.py (MASTER TASK v3, Part 4).

export type StockPlanStatus = "OK" | "WATCH" | "CRITICAL" | "OUT_OF_STOCK";
export type Confidence = "HIGH" | "MEDIUM" | "LOW" | "DATA_NOT_AVAILABLE";

export interface SeasonalityObserved {
  status: "OBSERVED";
  same_window_last_year_avg_daily_qty: number;
  ratio_vs_last_year: number | null;
  period: { from: string; to: string };
}

export interface SeasonalityNotAvailable {
  status: "DATA_NOT_AVAILABLE";
  reason: string;
}

export type Seasonality = SeasonalityObserved | SeasonalityNotAvailable;

export interface SmartStockItem {
  product_name: string;
  current_stock: number;
  status: StockPlanStatus;
  days_of_cover: number | null;
  movement_classification: string | null;
  confidence: Confidence;
  avg_daily_qty: number | null;
  consumption_window_days: number;
  distinct_sale_days_in_window: number;
  lead_time_days: number;
  lead_time_is_default: boolean;
  reorder_point: number | null;
  reorder_qty: number | null;
  pending_orders: { status: "DATA_NOT_AVAILABLE"; reason: string };
  seasonality: Seasonality;
}

export interface SmartStockPlanOk {
  status: "OK";
  data_as_of: string;
  service_item_count_excluded: number;
  items: SmartStockItem[];
  watch_count: number;
  critical_count: number;
  out_of_stock_count: number;
}

export interface SmartStockPlanUnavailable {
  status: "DATA_NOT_AVAILABLE";
  reason: string;
  items: [];
}

export type SmartStockPlan = SmartStockPlanOk | SmartStockPlanUnavailable;

export interface StockAlertCheckResult {
  status: "OK" | "DATA_NOT_AVAILABLE";
  reason?: string;
  data_as_of?: string;
  queued?: { dedupe_key: string; outbox_id: string; severity: string }[];
  skipped_duplicate?: string[];
  watch_count?: number;
  critical_count?: number;
  out_of_stock_count?: number;
}

// Phase 57 — types for the Daily Business Intelligence & Automated PDF
// Reporting API (fastapi_service/services/daily_report_service.py,
// agent_core/daily_reporting/*).

export const NOT_AVAILABLE = "NOT_AVAILABLE" as const;
export type MaybeUnavailable<T> = T | typeof NOT_AVAILABLE;

export interface OpeningBalanceHistoryEvent {
  event: "initial_setup" | "correction";
  effective_date: string;
  outstanding_total: number;
  source: string;
  verified: boolean;
  username: string;
  role: string;
  notes: string;
  timestamp: string;
  previous_effective_date: string | null;
  previous_outstanding_total: number | null;
}

export interface OpeningBalanceRecord {
  effective_date: string;
  outstanding_total: number;
  outstanding_by_customer: Record<string, number>;
  stock_by_product: Record<string, number>;
  source: string;
  verified: boolean;
  verified_by: string;
  verified_role: string;
  notes: string;
  created_at: string;
  updated_at: string;
  history: OpeningBalanceHistoryEvent[];
}

export interface DailyReportConfig {
  enabled: boolean;
  send_time: string;
  timezone: string;
  recipient_emails: string[];
  whatsapp_recipient: string | null;
  whatsapp_enabled: boolean;
  low_stock_threshold: number;
  updated_at: string | null;
  updated_by: string | null;
  history: Array<{ timestamp: string; username: string; role: string; changes: Record<string, unknown> }>;
}

export interface OutstandingCustomerRow {
  client_name: string;
  closing_balance: number;
  aging_category: MaybeUnavailable<string>;
  due_date: MaybeUnavailable<string>;
}

export interface OutstandingSection {
  closing_total: MaybeUnavailable<number>;
  closing_by_customer: Record<string, number>;
  opening_total: MaybeUnavailable<number>;
  today_invoices_total: number;
  today_invoices_count: number;
  implied_payments_and_adjustments: MaybeUnavailable<number>;
  implied_payments_note: string;
  aging: Record<string, number>;
  customers: OutstandingCustomerRow[];
  exceptions: string[];
}

export interface StockAlertRow {
  product_name: string;
  current_stock: number;
  threshold?: number;
}

export interface DispatchRow {
  date: string;
  customer: string;
  product: string;
  quantity: number;
  unit: string;
  reference: string;
  location: string;
}

export interface StockSection {
  closing_total_units: MaybeUnavailable<number>;
  closing_by_product: Record<string, number>;
  low_stock: StockAlertRow[];
  negative_stock: StockAlertRow[];
  dispatch_today: DispatchRow[];
  dispatch_today_total_qty: MaybeUnavailable<number>;
  implied_inward_today: MaybeUnavailable<number>;
  implied_inward_note: string;
  exceptions: string[];
}

export interface DailyReport {
  report_date: string;
  timezone: string;
  opening_setup_verified: boolean;
  outstanding: OutstandingSection;
  stock: StockSection;
  exceptions: string[];
  has_exceptions: boolean;
  all_sources_fresh: boolean;
}

export interface DeliveryRecord {
  delivery_id: string;
  report_date: string;
  channel: "email" | "whatsapp";
  recipients: string[];
  status: "SENT" | "FAILED" | "SKIPPED";
  reason: string | null;
  attempted_at: string;
  attempted_by: string;
  is_test: boolean;
}

export interface DailyReportStatus {
  opening_balance_set: boolean;
  opening_balance_verified: boolean;
  opening_balance_effective_date: string | null;
  latest_report_date: string | null;
  latest_report: DailyReport | null;
  recent_deliveries: DeliveryRecord[];
  config: DailyReportConfig;
  kill_switch_active: boolean;
  today_ist: string;
}

export interface SendReportResult {
  status: "completed" | "skipped";
  reason?: string;
  report_date: string;
  channels?: Record<string, { status: string; reason?: string; detail?: string }>;
  report?: DailyReport;
}

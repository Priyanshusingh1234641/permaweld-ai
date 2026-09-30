// Mirrors web/src/pages/Predictions.tsx's local shapes and
// fastapi_service/routers/predictions.py's return dicts.
export interface TenderWinRequest {
  client_name: string;
  tender_value: number;
  product_type: string;
  competition: "low" | "medium" | "high";
}

export interface TenderWinResult {
  client: string;
  tender_value: number;
  product: string;
  overall_rate: string;
  client_history: string;
  analysis: string;
}

export interface CashFlowRequest {
  months_ahead: number;
}

// `total_outstanding` here comes from the BILLING REGISTER's own
// `outstanding_amount` column (predictions.py::_predict_cash_flow()) —
// a real but DIFFERENT figure from the authoritative Accounts >
// Outstanding total (smart_accounts.py, ₹1,75,34,732.53). See
// BATCH5_COMPLETION_REPORT.md's Data Authority section — never merged,
// always labeled separately.
export interface CashFlowResult {
  months_ahead: number;
  total_outstanding: number;
  pending_count: number;
  critical_amt: number;
  monthly_avg: number;
  prediction: string;
}

export interface PricingRequest {
  client_name: string;
  service_type: string;
  scope_details: string;
  target_margin: number;
}

export interface PricingResult {
  suggestion: string;
}

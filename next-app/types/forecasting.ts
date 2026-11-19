// Mirrors forecasting.py's return shapes. Every function in this module
// reads data/permaweld.db (SQLite) — confirmed live this session to hold
// only FY2022-23 `sales` rows and a single-timestamp (2026-05-19) `stock`
// snapshot (same stale table Import Planning warns about, Batch 4). See
// BATCH5_COMPLETION_REPORT.md's Data Authority section.
export interface RevenueForecast {
  forecast: number;
  confidence: "Low" | "Medium" | "High";
  trend: string;
  current_month?: number;
  avg_3months?: number;
  growth_rate?: number;
  monthly_data?: { month: string; revenue: number; orders: number }[];
}

export interface DemandRow {
  product_name: string;
  category: string;
  closing_bal: number;
  days_remaining: number;
  restock_by: string;
  urgency: string;
  [key: string]: unknown;
}

export interface BusinessRisk {
  category: string;
  level: string;
  risk: string;
  impact: string;
  mitigation: string;
}

// RBAC audit fix (2026-11-19, Fix 5) — mirrors fastapi_service/routers/
// forecasting.py's ai_summary() route exactly: `generatedAt` is always
// present (the route's own cache value carries it from the moment it was
// first computed), never optional/undefined.
export interface AiForecastSummary {
  summary: string;
  generatedAt: string;
}

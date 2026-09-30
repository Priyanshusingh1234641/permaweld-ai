// Mirrors fastapi_service/routers/analytics.py's return shapes exactly —
// all real, sourced from utils/sales_loader.py's Excel-based sales
// register (the same source Sales/Batch 2 already uses), never SQLite.
export interface YearComparisonData {
  error?: string;
  year1: string;
  year2: string;
  revenue1: number;
  revenue2: number;
  revenue_growth_pct: number;
  clients1: number;
  clients2: number;
  client_growth_pct: number;
  transactions1: number;
  transactions2: number;
  monthly_comparison: { month: string; year1: number; year2: number }[];
  top_clients_comparison: { client: string; year1: number; year2: number; growth_pct: number }[];
  new_clients: number;
  lost_clients: number;
  retained_clients: number;
}

export interface GrowthData {
  monthly: { month: string; revenue: number; growth_pct: number | null; cumulative: number }[];
  client_growth: { month: string; unique_clients: number }[];
  best_month: { month: string; revenue: number } | null;
  worst_month: { month: string; revenue: number } | null;
  monthly_avg: number;
  rolling_avg_3m: number | null;
}

export interface SeasonalData {
  months: { month: string; total_revenue: number; avg_revenue: number; transactions: number }[];
  quarters: { quarter: string; revenue: number; transactions: number }[];
  peak_month: { month: string; revenue: number } | null;
  low_month: { month: string; revenue: number } | null;
  product_seasonality: { month: string; product: string; revenue: number }[];
}

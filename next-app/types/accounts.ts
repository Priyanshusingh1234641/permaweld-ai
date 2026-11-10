// Mirrors smart_accounts.py's calculate_pl / calculate_gst_analysis /
// calculate_salary_analysis / calculate_outstanding_analysis return
// dicts, and fastapi_service/routers/accounts.py's cashflow() shape,
// field-for-field. No field here is computed client-side — every number
// is exactly what the backend already returns.

// MASTER TASK v3, Item 7 (2026-11-10) — provisional -> final switch.
// Set only by reference/pnl_confirmation.json (an owner-edited config
// file, never code) via smart_accounts.py::_real_pl_from_tally(). A
// confirmation is always for one exact fiscal-year `period` — never
// global, and never implied by a different period being confirmed.
export interface PnlConfirmation {
  period: string;
  pnl_status: "accountant_confirmed";
  confirmed_by?: string;
  confirmed_on?: string;
}

export interface PlData {
  status?: "PROVISIONAL" | "ACCOUNTANT_CONFIRMED" | "ESTIMATED_FALLBACK";
  period?: string;
  pnl_confirmation?: PnlConfirmation | null;
  total_revenue: number;
  billing_revenue: number;
  sales_revenue: number;
  total_collected: number;
  total_outstanding: number;
  cogs: number;
  gross_profit: number;
  gp_margin: number;
  salaries_est: number;
  rent_est: number;
  admin_est: number;
  travel_expenses: number;
  total_opex: number;
  ebitda: number;
  ebitda_margin: number;
  tax_est: number;
  net_profit: number;
  np_margin: number;
  monthly_revenue: Record<string, number>;
  total_invoices: number;
  emp_count: number;
  rev_per_emp: number;
  collection_pct: number;
}

export interface CashflowData {
  total_revenue: number;
  total_outstanding: number;
  payment_status: { status: string; count: number }[];
  monthly_billing: { month: string; amount: number }[];
}

export interface GstData {
  total_revenue: number;
  karnataka_rev: number;
  other_state_rev: number;
  cgst: number;
  sgst: number;
  igst: number;
  total_gst: number;
  monthly_gst: Record<string, number>;
  effective_rate: number;
}

// calculate_outstanding_analysis() — the SOLE authoritative source for
// outstanding totals system-wide (DATA_AUTHORITY_FINAL_AUDIT.md). Never
// substitute or average with the separate SQLite ForecastingAgent
// trend_projection figure — that figure is not exposed by this endpoint
// and must never be fetched or shown as if it were this one.
export interface OutstandingData {
  total_outstanding: number;
  od_limit: number;
  od_pct: number;
  od_free: number;
  critical_amount: number;
  critical_count: number;
  overdue_count: number;
  top_outstanding: { client: string; amount: number }[];
  aging: Record<string, number>;
}

export interface SalaryData {
  emp_count: number;
  monthly_salary: number;
  monthly_pf: number;
  monthly_esi: number;
  monthly_total_ctc: number;
  total_annual_ctc: number;
  salary_pct_revenue: number;
  salary_structure: Record<string, { count: number; avg_salary: number }>;
  employees_identified: string[];
}

// smart_accounts.calculate_working_capital() — `receivables`/`od_used`
// come from load_all_billing()'s own `outstanding_amount` column, the
// SAME conceptual source as Predictions' Cash Flow tab (Batch 5), but
// live-verified this session to return a DIFFERENT figure from it
// (₹50,46,088.94 here vs. ₹74,47,938.63 there, at the same moment) —
// neither equals the authoritative Accounts > Outstanding total
// (₹1,75,34,732.53). All three are real; none are interchangeable.
export interface WorkingCapitalData {
  stock_value: number;
  receivables: number;
  payables_est: number;
  net_working_capital: number;
  od_limit: number;
  od_used: number;
  od_free: number;
  dso_days: number;
  inventory_turnover: number;
  days_inventory: number;
  cash_conversion_cycle: number;
  import_capital_usd: number;
  import_capital_inr: number;
  usd_rate: number;
}

// The canonical aging-bucket order — used to render `aging`/(implicitly)
// any bucket dict in the correct day-range sequence rather than
// object-key insertion order, which the backend does not guarantee.
export const AGING_BUCKET_ORDER = ["0-30", "30-60", "60-90", "90-180", "180-360", "360+"];

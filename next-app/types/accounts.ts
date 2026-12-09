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
  // Fields the backend genuinely returns as null in Tally-only mode,
  // because Tally has no equivalent for them — smart_accounts.py sets
  // each one to None explicitly rather than guessing a value (see
  // reference/TALLY_ONLY_MODE_PROGRESS.md). They were all typed as
  // non-nullable `number`, which is what let the P&L page call
  // `data.collection_pct.toFixed(1)` and crash the whole page with
  // "TypeError: Cannot read properties of null (reading 'toFixed')" on
  // 2026-12-09 — the type said it could never be null, so nothing
  // guarded it.
  total_revenue: number;
  billing_revenue: number | null;
  sales_revenue: number;
  total_collected: number | null;
  total_outstanding: number | null;
  cogs: number;
  gross_profit: number;
  gp_margin: number;
  salaries_est: number | null;
  rent_est: number | null;
  admin_est: number | null;
  travel_expenses: number | null;
  total_opex: number;
  ebitda: number;
  ebitda_margin: number;
  tax_est: number;
  net_profit: number;
  np_margin: number;
  monthly_revenue: Record<string, number>;
  total_invoices: number | null;
  emp_count: number | null;
  rev_per_emp: number | null;
  collection_pct: number | null;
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
// Added 2026-12-07 with the headline-source change (owner decision,
// pending the accountant). Tally reports two different answers for what
// is owed and they disagree; `total_outstanding` is now whichever one
// the single setting names as the headline, and these fields say which
// it is and how the other reconciles to it.
export interface OutstandingReconciliation {
  comparable: boolean;
  reason?: string | null;
  side?: string;
  bill_wise_total?: number;
  unadjusted_on_account?: number;
  ledger_balance?: number;
  /** "Bill-wise pending ₹X − unadjusted on-account/advances ₹Y = Ledger balance ₹Z" */
  reconciling_line?: string;
  difference?: number;
  difference_pct?: number;
  materially_different?: boolean;
  note?: string | null;
}

/** One party's contribution to the bill-wise vs ledger gap — what the
 *  accountant needs to fix the allocations in Tally. */
export interface OutstandingGapParty {
  party: string;
  bill_wise_pending: number;
  bill_count: number;
  ledger_balance: number | null;
  gap: number | null;
  ledger_found: boolean;
  oldest_overdue_days: number;
}

export interface OutstandingHeadlineSource {
  source: "ledger_balance" | "bill_wise";
  label: string;
  explanation: string;
  origin: "environment" | "stored" | "default";
  changed_at?: string | null;
  changed_by?: string | null;
  note?: string | null;
  other_source: string;
}

export interface OutstandingSideDetail {
  available: boolean;
  total?: number | null;
  bill_count?: number;
  party_count?: number;
  synced_at?: string | null;
  reason?: string | null;
  aging?: Record<string, number>;
  reconciliation?: OutstandingReconciliation;
  gap_by_party?: OutstandingGapParty[];
  headline?: { amount: number | null; source_label?: string; synced_at?: string | null };
}

export interface OutstandingData {
  /** THE headline figure — the ledger balance by default since
   *  2026-12-07. null when the chosen source has nothing synced, which
   *  is reported as "Not available", never substituted. */
  total_outstanding: number | null;
  od_limit: number;
  od_pct: number | null;
  od_free: number | null;
  critical_amount: number | null;
  critical_count: number | null;
  overdue_count: number | null;
  top_outstanding: { client: string; amount: number }[];
  /** The BILL-WISE ageing. Sums to bill_wise_total, NOT to
   *  total_outstanding, while the two Tally figures disagree. */
  aging: Record<string, number>;
  status?: string;
  reason?: string | null;
  source?: string;
  synced_at?: string | null;
  headline_source?: OutstandingHeadlineSource;
  reconciliation?: OutstandingReconciliation;
  receivables?: OutstandingSideDetail;
  payables?: OutstandingSideDetail;
  bill_wise_total?: number | null;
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

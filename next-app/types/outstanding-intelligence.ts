// Mirrors fastapi_service/routers/outstanding_intelligence.py +
// agent_core/outstanding_intelligence/* (Smart Features Phase 3).

export interface OutstandingCustomerRow {
  collection_priority_rank: number;
  client: string;
  total_outstanding: number;
  risk: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  risk_source: string;
  aging: Record<string, number>;
  overdue_days: number | null;
  is_overdue: boolean;
}

export interface OutstandingAlert {
  type: string;
  severity: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  source: string;
  timestamp: string;
  explanation: string;
}

export interface DailyOutstandingStatus {
  status?: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL" | "DATA_NOT_AVAILABLE";
  source?: string;
}

export interface OutstandingIntelligenceCurrent {
  status: string;
  outstanding_agent_result: {
    status: string;
    data: Record<string, unknown>;
    findings: unknown[];
    risk_level: string;
  };
  daily_status: DailyOutstandingStatus;
  customers: OutstandingCustomerRow[];
  number_of_customers_with_outstanding: number;
  aging_reconciled: boolean | null;
  // MASTER TASK v3 — multi-company fix. "tally_ledger_level" once
  // calculate_outstanding_analysis() is Tally-primary (the current
  // default); tally_data_as_of is only set (non-null) in that case.
  data_source?: string | null;
  tally_data_as_of?: string | null;
  alerts: OutstandingAlert[];
  data_authority_note: string;
}

export interface OutstandingComparisonWithDirection {
  status: "AVAILABLE" | "DATA_NOT_AVAILABLE";
  current_value?: number;
  previous_value?: number;
  absolute_change?: number;
  percentage_change?: number | null;
  previous_snapshot_date?: string;
  direction: "INCREASE" | "DECREASE" | "NO_CHANGE" | "DATA_NOT_AVAILABLE";
  reason?: string;
}

export interface OutstandingComparisonResponse {
  latest_snapshot_date: string | null;
  previous_snapshot_date: string | null;
  comparison: OutstandingComparisonWithDirection;
  alert: OutstandingAlert | null;
}

// Payables (Sundry Creditors) — MD-priority reconciliation pass
// (2026-12-02). Ledger-level, CURRENT balance only; ageing is honestly
// unavailable (no "Bills Payable" entity is ingested from Tally, unlike
// receivables' own per-bill "outstanding" entity).
export interface PayablesRow {
  ledger_name: string;
  closing_balance: number;
  gstin: string | null;
  state: string | null;
}

export interface Payables {
  /**
   * Tally's own Balance Sheet "Sundry Creditors" group total — NOT the
   * sum of `rows`. See the backend note in
   * fastapi_service/routers/outstanding_intelligence.py: this used to be
   * the ledger-level sum, which overstated payables by 81% on
   * 2026-12-09 (30,92,575.53 vs Tally's 17,06,449.04). `null` means the
   * headline is genuinely unavailable — read
   * `total_payables_unavailable_reason` and show that, never
   * `ledger_level_sum` as a stand-in.
   */
  total_payables: number | null;
  total_payables_source: string | null;
  total_payables_synced_at: string | null;
  total_payables_unavailable_reason: string | null;
  /** Sum of `rows`' closing balances — the reconciling detail, not the total. */
  ledger_level_sum: number | null;
  /** ledger_level_sum − total_payables, for the reconciling line. */
  ledger_level_difference: number | null;
  total_vendors: number | null;
  top_payables: { vendor: string; amount: number }[];
  rows: PayablesRow[];
  ageing_available: false;
  as_of: string | null;
}

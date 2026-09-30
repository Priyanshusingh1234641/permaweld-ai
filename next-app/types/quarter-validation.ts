// Mirrors quarter_validation.py's get_quarter_validation_report() return
// shape. Source: data/permaweld.db's `sales` table — confirmed live this
// session to contain only FY2022-23 rows. `current_revenue`/
// `current_orders` are 0 whenever no row for the real current year+quarter
// exists (fixed this batch — previously silently reused a prior year's
// same-labeled quarter, see BATCH5_COMPLETION_REPORT.md).
export interface QuarterlyDataRow {
  quarter: string;
  year: string;
  transactions: number;
  revenue: number;
  customers: number;
  [key: string]: unknown;
}

export interface TopCustomerRow {
  customer_name: string;
  orders: number;
  revenue: number;
}

export interface CustomerMovementRow {
  Category: string;
  Count: number;
  Names: string;
}

export interface QuarterValidationReport {
  quarter: string;
  period: string;
  current_revenue: number;
  current_orders: number;
  quarterly_data: QuarterlyDataRow[];
  top_customers: TopCustomerRow[];
  customer_movement: CustomerMovementRow[];
}

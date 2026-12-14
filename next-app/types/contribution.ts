// Contribution — the MD's brief, 2026-12-14.
// Mirrors fastapi_service/routers/contribution.py's response shapes.
//
// `coverage` is required on every response type on purpose. Roughly a
// third of a quarter's invoice-line sales still cannot be costed, and a
// contribution total shown without that number reads as the whole
// business. Making it non-optional means a tab cannot be written that
// forgets to render it.

export interface ContributionCoverage {
  period: { label: string; start: string; end: string };
  sales_total_from_lines: number | null;
  sales_costed: number | null;
  sales_uncosted_goods: number | null;
  sales_services: number | null;
  coverage_pct: number | null;
  products_costed: number;
  products_uncosted: number;
  products_service: number;
  /** One plain-English line, written in the backend so the screen and
   *  PermaBot can never word it differently. */
  headline: string;
  /** ISO date of the Tally stock sync behind every figure costed from
   *  Tally's average cost (`tally_stock_valuation_rate`). Null when the
   *  sync date cannot be read — the page then omits the date rather than
   *  inventing one. */
  cost_as_of: string | null;
  /** The exact sentence the page prints beside any Tally-average-cost
   *  figure, e.g. "estimate — cost from Tally average cost as of
   *  13 Dec 2026". Worded in the backend for the same reason `headline`
   *  is, so the screen and PermaBot cannot drift. */
  cost_as_of_note: string;
}

export interface ContributionProduct {
  product_name: string;
  product_group: string;
  qty_sold: number | null;
  sales_value: number | null;
  cost_of_goods_sold: number | null;
  contribution: number | null;
  contribution_pct: number | null;
  cost_per_unit: number | null;
  cost_method: string;
  cost_method_label: string;
  is_estimate: boolean;
  is_service: boolean;
  invoice_lines: number;
  source_note: string;
}

export interface ContributionGroup {
  product_group: string;
  sales_value: number;
  /** Only the part of this group we could cost — the bar is drawn on
   *  this, never on sales_value, or a group would look fully costed. */
  costed_sales: number;
  contribution: number;
  contribution_pct: number | null;
  products: number;
  products_costed: number;
}

export interface ContributionTotals {
  sales_total_from_lines: number | null;
  sales_costed: number | null;
  sales_uncosted_goods: number | null;
  sales_services: number | null;
  cost_of_goods_sold: number | null;
  contribution: number | null;
  contribution_pct_of_costed_sales: number | null;
  products_costed: number;
  products_uncosted: number;
  products_service: number;
  coverage_pct_of_line_sales: number | null;
  estimated_products: number;
}

export interface SheetStatus {
  available: boolean;
  reason: string;
  rows: number;
  path: string;
}

export interface ContributionSummary {
  status: string;
  coverage: ContributionCoverage;
  totals: ContributionTotals;
  inputs: { landed_costs: SheetStatus; contracts: SheetStatus };
  top_contributors: ContributionProduct[];
  lowest_contributors: ContributionProduct[];
  by_group: ContributionGroup[];
  currency: {
    available: boolean;
    reason?: string;
    first_rate: number | null;
    last_rate: number | null;
    rate_change_pct: number | null;
    extra_inr_at_latest_rate: number | null;
    invoice_inr_actually_booked: number | null;
    shipment_count: number | null;
  };
  contracts_summary: Record<string, unknown>;
}

export interface ContributionProducts {
  status: string;
  coverage: ContributionCoverage;
  products: ContributionProduct[];
  method_counts: Record<string, number>;
}

export interface ContributionShipment {
  order_no: string | null;
  voucher_no: string;
  shipment_date: string;
  supplier_name: string;
  usd_amount: number | null;
  exchange_rate: number | null;
  invoice_inr: number | null;
  customs_duty: number | null;
  freight: number | null;
  clearing_and_carriage: number | null;
  landed_cost: number | null;
  items_declared: number;
  units_landed: number | null;
  landed_cost_per_unit: number | null;
  units_sold_in_period: number | null;
  sales_from_items: number | null;
  contribution: number | null;
  contribution_pct: number | null;
  cost_method: string;
  cost_method_label: string;
  is_estimate: boolean;
  note: string;
}

export interface ContributionShipments {
  status: string;
  coverage: ContributionCoverage;
  shipments: ContributionShipment[];
  shipment_coverage: {
    shipments: number;
    with_exchange_rate: number;
    with_usd_amount: number;
    with_order_no: number;
    with_clearing_matched: number;
    with_stock_lines: number;
  };
  unmatched_clearing: { amount: number; voucher_count: number };
  caveat: string;
}

export interface RateMovement {
  available: boolean;
  reason: string;
  shipment_count?: number;
  first_shipment_date?: string;
  last_shipment_date?: string;
  first_rate?: number;
  last_rate?: number;
  rate_change?: number;
  rate_change_pct?: number;
  total_usd?: number;
  /** USD x rate — a RECONSTRUCTION, and higher than what Tally booked,
   *  because the narration's USD is often gross of a rebate never paid. */
  cost_at_actual_rates?: number;
  invoice_inr_actually_booked?: number;
  reconstruction_gap?: number;
  cost_if_all_at_first_rate?: number;
  cost_if_all_at_last_rate?: number;
  extra_inr_at_latest_rate?: number;
  basis?: string;
  shipments?: {
    shipment_date: string;
    order_no: string | null;
    supplier_name: string;
    usd_amount: number | null;
    exchange_rate: number | null;
    invoice_inr: number | null;
    landed_cost: number | null;
  }[];
}

export interface WhatIfResult {
  available: boolean;
  reason?: string;
  move_pct?: number;
  reference_rate?: number;
  hypothetical_rate?: number;
  stock_cost_change?: number | null;
  contract_contribution_change?: number | null;
  stock_detail?: {
    product_name: string;
    closing_qty: number | null;
    cost_per_unit: number | null;
    current_cost_value: number | null;
    cost_change: number | null;
    is_estimate: boolean;
  }[];
  contract_detail?: Record<string, unknown>[];
  basis?: string;
}

export interface ContributionCurrency {
  status: string;
  coverage: ContributionCoverage;
  rate_movement: RateMovement;
  reference_rate: number | null;
  what_if?: WhatIfResult;
}

export interface ContributionContract {
  customer_name: string;
  product_name: string;
  contract_rate: number | null;
  start_date: string | null;
  end_date: string | null;
  price_revision_allowed: boolean | null;
  months_remaining: number | null;
  is_expired: boolean;
  cost_per_unit_now: number | null;
  cost_method: string;
  cost_method_label: string;
  is_estimate: boolean;
  margin_per_unit: number | null;
  margin_pct: number | null;
  qty_sold_in_period: number | null;
  sales_value_in_period: number | null;
  contribution_total: number | null;
  is_loss_making: boolean;
  is_low_margin: boolean;
  note: string;
}

export interface ContributionContracts {
  status: string;
  coverage: ContributionCoverage;
  available: boolean;
  reason: string;
  what_is_needed?: string;
  contracts: ContributionContract[];
  summary: Record<string, number | null>;
  as_of?: string;
}

export interface PeriodOption {
  label: string;
  start: string;
  end: string;
}

export interface ContributionPeriods {
  status: string;
  default: PeriodOption;
  options: PeriodOption[];
}

/** Plain-English label per cost method — kept short enough for a table
 *  cell. The long form comes from the backend's cost_method_label. */
export const COST_METHOD_SHORT: Record<string, string> = {
  landed_cost_template: "Landed cost sheet",
  tally_stock_valuation_rate: "Tally stock value",
  purchase_line_weighted_average: "Purchase invoices",
  product_group_purchase_ledger: "Group ledger",
  service_no_cogs: "Service — no cost",
  not_available: "No cost available",
};

export function costMethodShort(method: string): string {
  return COST_METHOD_SHORT[method] ?? method;
}

/** Tally's own per-item stock valuation rate — mirrors
 *  agent_core/contribution/config.py's METHOD_TALLY_STOCK_RATE. A figure
 *  costed this way is an ESTIMATE: the rate is a stock valuation, not an
 *  invoice, and it appears to exclude customs duty. So anything built
 *  from it must be labelled as an estimate and carry the date the rate
 *  was read. */
export const METHOD_TALLY_STOCK_RATE = "tally_stock_valuation_rate";

/** True when this figure rests on Tally's average cost. */
export function isFromTallyAverageCost(method: string): boolean {
  return method === METHOD_TALLY_STOCK_RATE;
}

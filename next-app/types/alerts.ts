// Smart Features Phase 7 — Smart Alert Center. UnifiedAlert is a common
// display shape for alerts that already exist in five separate,
// already-authoritative sources (OutstandingAlert, StockAlert, quotation
// possible_duplicates, AutomationStatus failures/circuit breakers, and
// ApprovalContext data-source-discrepancy flags). Nothing here computes a
// new business figure — every field is read or losslessly reshaped from an
// existing real response. See SMART_ALERT_CENTER_RULES.md.

// Smart Features Phase 8 — "sales" added (Part 2), sourced from
// DailySummary.sales.findings / .most_recent_day.freshness_warning — the
// SAME md-only ["daily-summary"] response the Command Center already
// fetches. See SALES_ALERT_RULES.md.
// MASTER TASK v3, Part 5 — "data_accuracy" added, sourced from
// DataAccuracyReport.findings (agent_core/data_accuracy/service.py) — the
// SAME md-only ["data-accuracy-report"] response the /data-accuracy page
// already fetches. A DIFFERENT category from the pre-existing "data_quality"
// (Approval Engine discrepancy flags) — see alert_categories.py's own note.
// MASTER TASK v3, Item 8b — "smart_stock" added, sourced from the NEW
// Tally-based Smart Stock Calculator (GET /api/smart-stock/report) —
// a DIFFERENT category from the pre-existing "stock" (the OLDER,
// Excel-sourced stock_intelligence_service).
export type AlertCategory = "outstanding" | "stock" | "smart_stock" | "quotation" | "automation" | "data_quality" | "sales" | "data_accuracy";
export type AlertSeverity = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
export type AlertFreshness = "real" | "stale" | "unknown";

// Smart Features Phase 8 Part 3 — ACTIVE (the default) or ACKNOWLEDGED
// (a specific authorized human has reviewed THIS exact alert occurrence).
// No RESOLVED state — acknowledgement never means the business issue is
// fixed. See ALERT_ACKNOWLEDGEMENT_ARCHITECTURE.md.
export type AlertStatus = "ACTIVE" | "ACKNOWLEDGED";

export interface UnifiedAlert {
  /** Deterministic identity: `${category}:${type}:${source}` — never random,
   * so the exact same underlying condition always produces the exact same
   * id across independent fetches/polls. See ALERT_DEDUPLICATION_RULES.md. */
  id: string;
  category: AlertCategory;
  severity: AlertSeverity;
  /** The real originating entity (customer name, product name, agent id,
   * circuit breaker name, approval id) — never a fabricated label. */
  source: string;
  timestamp: string;
  dataFreshness: AlertFreshness;
  explanation: string;
  recommendedAction: string;
  /** Where a human should go to act on this — always a real, existing route. */
  href: string;
  /** ACTIVE unless a real, matching (id + explanation) acknowledgement
   * record exists — see lib/domain/alert-center.ts::applyAcknowledgements. */
  status: AlertStatus;
}

export const SEVERITY_ORDER: AlertSeverity[] = ["CRITICAL", "HIGH", "MEDIUM", "LOW"];

// Mirrors agent_core/alerts/alert_acknowledgement_store.py's
// AcknowledgementRecord.to_dict() verbatim.
export interface AcknowledgementRecord {
  alert_id: string;
  explanation: string;
  acknowledged_by: string;
  role: string;
  acknowledged_at: string;
  history: { event: string; username: string; role: string; timestamp: string; explanation: string }[];
}

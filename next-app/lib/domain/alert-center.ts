import type { OutstandingAlert } from "@/types/outstanding-intelligence";
import type { StockAlert } from "@/types/stock-intelligence";
import type { QuotationIntelligenceSummary } from "@/types/quotation";
import type { AutomationStatus } from "@/types/automation";
import type { ApprovalRecord } from "@/types/approvals";
import type { SalesResult } from "@/types/daily-summary";
import type { AcknowledgementRecord, AlertCategory, AlertSeverity, UnifiedAlert } from "@/types/alerts";
import { SEVERITY_ORDER } from "@/types/alerts";
import { hasDataSourceDiscrepancy } from "@/components/shared/discrepancy-warning";
import type { DataAccuracyReport } from "@/types/data-accuracy";
import type { SmartStockPlan, StockPlanStatus } from "@/types/smart-stock";

// Smart Features Phase 7 — Smart Alert Center aggregation. Every function
// below is a pure reshape of an already-fetched, already-authoritative API
// response into the common UnifiedAlert shape (types/alerts.ts). Nothing
// here recomputes a business figure, invents a financial-risk formula, or
// fetches an extra source just to manufacture a warning — see
// SMART_ALERT_CENTER_RULES.md and SMART_PHASE7_DATA_AUTHORITY_REPORT.md.
//
// Alert identity mirrors agent_core/automation/event_deduplication.py's own
// fingerprint concept (`f"{event_type}:{source}"`) — translated to the
// frontend as `${category}:${type}:${source}`, deterministic and never
// random, so the same underlying condition always produces the same id
// across independent polls. See ALERT_DEDUPLICATION_RULES.md.

function slug(value: string): string {
  return value.trim().toLowerCase().replace(/\s+/g, "-");
}

// Fixed, documented recommended-action copy per category — UI guidance
// text, not a computed business rule. Never varies per severity or figure.
const RECOMMENDED_ACTION: Record<AlertCategory, string> = {
  outstanding: "Review customer collection status.",
  stock: "Review stock levels and reconcile if needed.",
  smart_stock: "Review days-of-cover and reorder quantity on the Smart Stock Calculator tab.",
  quotation: "Review possible duplicate quotations before sending.",
  automation: "Investigate the automation failure or circuit breaker.",
  data_quality: "Review the flagged data-source discrepancy before acting on this figure.",
  sales: "Review the sales finding and confirm whether follow-up is needed.",
  data_accuracy: "Open the Data Accuracy page, see which figure to trust, and confirm with the accountant before reporting it further.",
};

// Fixed, documented per-category freshness label — these categories do not
// individually carry a per-alert freshness field today, so a single,
// honest, category-level label is used instead of guessing per item.
const CATEGORY_FRESHNESS: Record<AlertCategory, UnifiedAlert["dataFreshness"]> = {
  outstanding: "real",
  stock: "real",
  smart_stock: "real",
  quotation: "real",
  automation: "real",
  data_quality: "unknown",
  sales: "real",
  // Every data_accuracy finding is already a comparison against Tally's
  // own real report totals (agent_core/data_accuracy/service.py) — never
  // an estimate — so "real" here, same as the other rule-based categories.
  data_accuracy: "real",
};

const CATEGORY_HREF: Record<Exclude<AlertCategory, "data_quality">, string> = {
  outstanding: "/outstanding",
  stock: "/stock-intelligence",
  smart_stock: "/stock-intelligence",
  quotation: "/quotations",
  automation: "/automation",
  sales: "/command-center",
  data_accuracy: "/data-accuracy",
};

export function outstandingAlertsToUnified(alerts: OutstandingAlert[]): UnifiedAlert[] {
  return alerts.map((a) => ({
    id: `outstanding:${slug(a.type)}:${slug(a.source)}`,
    category: "outstanding",
    severity: a.severity,
    source: a.source,
    timestamp: a.timestamp,
    dataFreshness: CATEGORY_FRESHNESS.outstanding,
    explanation: a.explanation,
    recommendedAction: RECOMMENDED_ACTION.outstanding,
    href: CATEGORY_HREF.outstanding,
    status: "ACTIVE",
  }));
}

export function stockAlertsToUnified(alerts: StockAlert[]): UnifiedAlert[] {
  return alerts.map((a) => ({
    id: `stock:${slug(a.type)}:${slug(a.source)}`,
    category: "stock",
    severity: a.severity,
    source: a.source,
    timestamp: a.timestamp,
    dataFreshness: CATEGORY_FRESHNESS.stock,
    explanation: a.explanation,
    recommendedAction: RECOMMENDED_ACTION.stock,
    href: CATEGORY_HREF.stock,
    status: "ACTIVE",
  }));
}

// MASTER TASK v3, Item 8b (2026-11-10) — the NEW, Tally-based Smart Stock
// Calculator (agent_core/stock_intelligence/smart_stock_calculator.py),
// wired into the Alert Center for the first time (Part 4's own "Known
// gaps" #1 — deferred then over a real-SMTP risk that no longer applies,
// see agent_core/alerts/alert_observation.py::_observe_smart_stock()'s
// own comment for why). OK items never appear here — only WATCH/CRITICAL/
// OUT_OF_STOCK, same severity mapping the backend observer uses.
const SMART_STOCK_SEVERITY: Partial<Record<StockPlanStatus, AlertSeverity>> = {
  OUT_OF_STOCK: "CRITICAL",
  CRITICAL: "HIGH",
  WATCH: "MEDIUM",
};

export function smartStockAlertsToUnified(plan: SmartStockPlan): UnifiedAlert[] {
  if (plan.status !== "OK") return [];
  const alerts: UnifiedAlert[] = [];
  for (const item of plan.items) {
    const severity = SMART_STOCK_SEVERITY[item.status];
    if (!severity) continue; // OK — not a risk, never surfaced as an alert
    const coverText =
      typeof item.days_of_cover === "number" ? `${item.days_of_cover.toFixed(1)} day(s) of cover left` : "no recent movement to estimate cover from";
    alerts.push({
      id: `smart_stock:${slug(item.status)}:${slug(item.product_name)}`,
      category: "smart_stock",
      severity,
      source: item.product_name,
      timestamp: plan.data_as_of,
      dataFreshness: CATEGORY_FRESHNESS.smart_stock,
      explanation: `${item.product_name}: ${item.status.replace(/_/g, " ")} — ${coverText} (confidence: ${item.confidence}).`,
      recommendedAction: RECOMMENDED_ACTION.smart_stock,
      href: CATEGORY_HREF.smart_stock,
      status: "ACTIVE",
    });
  }
  return alerts;
}

// Smart Features Phase 8 Part 2 — Sales Intelligence Alerts. Every finding
// here is read verbatim from SalesIntelligenceAgent's own already-shipped,
// already-threshold-driven findings (monthly_revenue_drop: real 15% drop
// threshold; customer_concentration/product_concentration: real 30%/60%
// thresholds — see agent_core/agents/sales_intelligence_agent.py and
// _shared_sales_data.py::compute_concentration_risk()). No new threshold
// or calculation is introduced here — see SALES_ALERT_RULES.md. `sales` is
// the `DailySummary.sales` section from the SAME `["daily-summary"]`
// response the Command Center already fetches (md-only server-side).
function mapFindingSeverity(raw: string | undefined): AlertSeverity {
  const upper = (raw ?? "").toUpperCase();
  if (upper === "CRITICAL" || upper === "HIGH" || upper === "MEDIUM" || upper === "LOW") return upper as AlertSeverity;
  // Honest, disclosed fallback for a missing/unexpected severity value —
  // never silently dropped, never guessed as CRITICAL.
  return "MEDIUM";
}

export function salesAlertsToUnified(sales: SalesResult, generatedAt: string): UnifiedAlert[] {
  const findingAlerts: UnifiedAlert[] = sales.findings.map((f) => ({
    id: `sales:${slug(f.type ?? "finding")}:SalesIntelligenceAgent`,
    category: "sales",
    severity: mapFindingSeverity(f.severity),
    source: "SalesIntelligenceAgent.findings",
    timestamp: generatedAt,
    dataFreshness: CATEGORY_FRESHNESS.sales,
    explanation: f.message ?? `${f.type ?? "Sales finding"} detected.`,
    recommendedAction: RECOMMENDED_ACTION.sales,
    href: CATEGORY_HREF.sales,
    status: "ACTIVE",
  }));

  const freshnessWarning = sales.most_recent_day.freshness_warning;
  const freshnessAlert: UnifiedAlert[] = freshnessWarning
    ? [
        {
          id: "sales:sales_data_freshness:SalesIntelligenceAgent",
          category: "sales",
          // Fixed, disclosed severity for a data-freshness note — a
          // freshness warning describes the DATA, not a computed business
          // risk, so it is never assigned CRITICAL/HIGH.
          severity: "MEDIUM" as AlertSeverity,
          source: "SalesIntelligenceAgent.most_recent_day",
          timestamp: generatedAt,
          dataFreshness: CATEGORY_FRESHNESS.sales,
          explanation: freshnessWarning,
          recommendedAction: RECOMMENDED_ACTION.sales,
          href: CATEGORY_HREF.sales,
          status: "ACTIVE" as const,
        },
      ]
    : [];

  return [...findingAlerts, ...freshnessAlert];
}

// Duplicate-quotation groups carry no severity/timestamp of their own — a
// fixed MEDIUM severity is used for every group (never a computed risk
// score) and "now" is not stamped; the group's own `date` field (the
// quotations' shared date) is the real, honest timestamp to show instead of
// fabricating a detection time that doesn't exist in the source data.
export function quotationDuplicatesToUnified(summary: QuotationIntelligenceSummary): UnifiedAlert[] {
  return summary.possible_duplicates.groups.map((g) => ({
    id: `quotation:possible_duplicate:${slug(g.client)}:${slug(g.date)}`,
    category: "quotation",
    severity: "MEDIUM" as AlertSeverity,
    source: g.client,
    timestamp: g.date,
    dataFreshness: CATEGORY_FRESHNESS.quotation,
    explanation: `${g.count} quotations for ${g.client} on ${g.date} (${g.quote_nos.join(", ")}) — possible duplicate.`,
    recommendedAction: RECOMMENDED_ACTION.quotation,
    href: CATEGORY_HREF.quotation,
    status: "ACTIVE",
  }));
}

// Automation failures/open circuit breakers are md-only (see
// SMART_ALERT_CENTER_RULES.md — mirrors agent-core/operations' own
// requireRole("md")). Severity reuses the backend's own `recoverable`
// field (a real signal) rather than inventing a formula: a non-recoverable
// failure is CRITICAL, a recoverable one is HIGH. An open circuit breaker
// is HIGH; half-open (mid-recovery) is MEDIUM.
export function automationAlertsToUnified(status: AutomationStatus): UnifiedAlert[] {
  const failureAlerts: UnifiedAlert[] = status.recent_failures.map((f) => ({
    id: `automation:${slug(f.error_type)}:${slug(f.agent ?? f.component)}`,
    category: "automation",
    severity: f.recoverable ? "HIGH" : "CRITICAL",
    source: f.agent ?? f.component,
    timestamp: f.timestamp,
    dataFreshness: CATEGORY_FRESHNESS.automation,
    explanation: f.error_message,
    recommendedAction: RECOMMENDED_ACTION.automation,
    href: CATEGORY_HREF.automation,
    status: "ACTIVE",
  }));

  const breakerAlerts: UnifiedAlert[] = Object.values(status.circuit_breakers)
    .filter((cb) => cb.state !== "closed")
    .map((cb) => ({
      id: `automation:circuit_${cb.state}:${slug(cb.name)}`,
      category: "automation",
      severity: cb.state === "open" ? "HIGH" : "MEDIUM",
      source: cb.name,
      timestamp: status.checked_at,
      dataFreshness: CATEGORY_FRESHNESS.automation,
      explanation: `Circuit breaker "${cb.name}" is ${cb.state.toUpperCase()} (${cb.consecutive_failures}/${cb.failure_threshold} consecutive failures).`,
      recommendedAction: RECOMMENDED_ACTION.automation,
      href: CATEGORY_HREF.automation,
      status: "ACTIVE",
    }));

  return [...failureAlerts, ...breakerAlerts];
}

// Data-source discrepancy — reuses the EXISTING Insights-page detection
// (components/shared/discrepancy-warning.tsx::hasDataSourceDiscrepancy),
// never a new discrepancy-detection mechanism, and never fetches
// forecasting_agent/outstanding_agent together just to manufacture one
// (Part 5's explicit instruction). Severity reuses the approval's own real
// `risk_level` — never a fixed/invented constant.
export function discrepancyAlertsToUnified(approvals: ApprovalRecord[]): UnifiedAlert[] {
  return approvals
    .filter((a) => hasDataSourceDiscrepancy(a.context.reason))
    .map((a) => ({
      id: `data_quality:discrepancy:${a.approval_id}`,
      category: "data_quality" as AlertCategory,
      severity: a.context.risk_level.toUpperCase() as AlertSeverity,
      source: a.context.supporting_agents.join(", "),
      timestamp: a.created_at,
      dataFreshness: CATEGORY_FRESHNESS.data_quality,
      explanation: a.context.reason,
      recommendedAction: RECOMMENDED_ACTION.data_quality,
      href: `/approvals/${a.approval_id}`,
      status: "ACTIVE" as const,
    }));
}

// MASTER TASK v3, Part 5 — Data Accuracy findings
// (agent_core/data_accuracy/service.py's own MATCHED/DISCREPANCY DETECTED/
// MULTIPLE SOURCES DISAGREE vocabulary), read verbatim from the SAME
// ["data-accuracy-report"] response the /data-accuracy page already
// fetches. Severity is lowercase in that report ("low"/"medium"/"high"/
// "critical") — mapped to this page's uppercase AlertSeverity, never a
// new scale. `checked_at` is the real time the backend ran the check
// (never "now"), same honesty rule as quotation's own group `date`.
function mapDataAccuracySeverity(raw: string): AlertSeverity {
  const upper = raw.toUpperCase();
  if (upper === "CRITICAL" || upper === "HIGH" || upper === "MEDIUM" || upper === "LOW") return upper as AlertSeverity;
  return "MEDIUM";
}

export function dataAccuracyAlertsToUnified(report: DataAccuracyReport): UnifiedAlert[] {
  return report.findings.map((f) => ({
    id: `data_accuracy:${slug(f.id ?? f.type)}`,
    category: "data_accuracy" as AlertCategory,
    severity: mapDataAccuracySeverity(f.severity),
    source: "Data Accuracy Agent",
    timestamp: report.checked_at,
    dataFreshness: CATEGORY_FRESHNESS.data_accuracy,
    explanation: f.message,
    recommendedAction: RECOMMENDED_ACTION.data_accuracy,
    href: CATEGORY_HREF.data_accuracy,
    status: "ACTIVE" as const,
  }));
}

// Deduplication: the SAME underlying condition (identical category+type+
// source) must never render as multiple cards. Since nothing here is
// persisted — every call re-derives alerts fresh from the currently-fetched
// authoritative responses — the effective "window" is the caller's own
// TanStack Query staleTime/refetchInterval (see ALERT_DEDUPLICATION_RULES.md),
// and "reactivation" is simply the same id reappearing in a later fetch
// because the real condition still exists. First occurrence wins.
export function dedupeAlerts(alerts: UnifiedAlert[]): UnifiedAlert[] {
  const seen = new Map<string, UnifiedAlert>();
  for (const a of alerts) {
    if (!seen.has(a.id)) seen.set(a.id, a);
  }
  return [...seen.values()];
}

export function sortAlertsBySeverity(alerts: UnifiedAlert[]): UnifiedAlert[] {
  return [...alerts].sort((a, b) => SEVERITY_ORDER.indexOf(a.severity) - SEVERITY_ORDER.indexOf(b.severity));
}

export function groupAlertsBySeverity(alerts: UnifiedAlert[]): { severity: AlertSeverity; items: UnifiedAlert[] }[] {
  const sorted = sortAlertsBySeverity(alerts);
  return SEVERITY_ORDER.map((severity) => ({ severity, items: sorted.filter((a) => a.severity === severity) })).filter(
    (g) => g.items.length > 0
  );
}

// Smart Features Phase 7 — Part 9 voice integration ("Show critical
// issues"). A short spoken summary only: counts by severity, never the
// full alert list read aloud (Part 7's own "speak a short summary, then
// navigate" rule from Phase 6 applies identically here).
export function buildAlertCenterSpokenSummary(alerts: UnifiedAlert[]): string {
  if (alerts.length === 0) return "No active alerts right now.";
  const critical = alerts.filter((a) => a.severity === "CRITICAL").length;
  const high = alerts.filter((a) => a.severity === "HIGH").length;
  const rest = alerts.length - critical - high;
  const parts: string[] = [];
  if (critical > 0) parts.push(`${critical} critical`);
  if (high > 0) parts.push(`${high} high`);
  if (rest > 0) parts.push(`${rest} other`);
  return `There ${alerts.length === 1 ? "is" : "are"} ${alerts.length} active alert${alerts.length === 1 ? "" : "s"}: ${parts.join(", ")} priority.`;
}

// Smart Features Phase 8 Part 3 — overlays real acknowledgement records
// onto already-built alerts. An alert is ACKNOWLEDGED only when a stored
// record exists for its exact id AND the stored explanation text still
// matches the alert's CURRENT explanation — if the underlying condition's
// message has changed since it was acknowledged, this correctly reports
// ACTIVE again (see agent_core/alerts/alert_acknowledgement_store.py's
// identical rule and ALERT_ACKNOWLEDGEMENT_ARCHITECTURE.md). Never mutates
// business data; this only changes a display field on the alert object.
export function applyAcknowledgements(alerts: UnifiedAlert[], acknowledgements: AcknowledgementRecord[]): UnifiedAlert[] {
  const byId = new Map(acknowledgements.map((a) => [a.alert_id, a]));
  return alerts.map((alert) => {
    const record = byId.get(alert.id);
    const status: UnifiedAlert["status"] = record && record.explanation === alert.explanation ? "ACKNOWLEDGED" : "ACTIVE";
    return status === alert.status ? alert : { ...alert, status };
  });
}

export function buildUnifiedAlerts(sources: {
  outstanding?: OutstandingAlert[];
  stock?: StockAlert[];
  smartStock?: SmartStockPlan;
  quotation?: QuotationIntelligenceSummary;
  automation?: AutomationStatus;
  approvals?: ApprovalRecord[];
  sales?: { result: SalesResult; generatedAt: string };
  dataAccuracy?: DataAccuracyReport;
  acknowledgements?: AcknowledgementRecord[];
}): UnifiedAlert[] {
  const all: UnifiedAlert[] = [
    ...(sources.outstanding ? outstandingAlertsToUnified(sources.outstanding) : []),
    ...(sources.stock ? stockAlertsToUnified(sources.stock) : []),
    ...(sources.smartStock ? smartStockAlertsToUnified(sources.smartStock) : []),
    ...(sources.quotation ? quotationDuplicatesToUnified(sources.quotation) : []),
    ...(sources.automation ? automationAlertsToUnified(sources.automation) : []),
    ...(sources.approvals ? discrepancyAlertsToUnified(sources.approvals) : []),
    ...(sources.sales ? salesAlertsToUnified(sources.sales.result, sources.sales.generatedAt) : []),
    ...(sources.dataAccuracy ? dataAccuracyAlertsToUnified(sources.dataAccuracy) : []),
  ];
  const deduped = dedupeAlerts(all);
  return sources.acknowledgements ? applyAcknowledgements(deduped, sources.acknowledgements) : deduped;
}

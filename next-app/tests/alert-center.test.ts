import { describe, expect, it } from "vitest";
import {
  applyAcknowledgements,
  automationAlertsToUnified,
  buildAlertCenterSpokenSummary,
  buildUnifiedAlerts,
  dataAccuracyAlertsToUnified,
  dedupeAlerts,
  discrepancyAlertsToUnified,
  groupAlertsBySeverity,
  outstandingAlertsToUnified,
  quotationDuplicatesToUnified,
  salesAlertsToUnified,
  smartStockAlertsToUnified,
  stockAlertsToUnified,
} from "@/lib/domain/alert-center";
import type { OutstandingAlert } from "@/types/outstanding-intelligence";
import type { StockAlert } from "@/types/stock-intelligence";
import type { QuotationIntelligenceSummary } from "@/types/quotation";
import type { AutomationStatus, FailureRecord, CircuitBreakerState } from "@/types/automation";
import type { ApprovalRecord } from "@/types/approvals";
import type { SalesResult } from "@/types/daily-summary";
import type { AcknowledgementRecord, UnifiedAlert } from "@/types/alerts";
import type { DataAccuracyReport } from "@/types/data-accuracy";
import type { SmartStockItem, SmartStockPlan } from "@/types/smart-stock";

// Smart Features Phase 7 — Smart Alert Center: identity, deduplication,
// data-authority, and severity-grouping tests (Part 12).

function makeOutstandingAlert(overrides: Partial<OutstandingAlert> = {}): OutstandingAlert {
  return {
    type: "clients_at_critical_risk",
    severity: "CRITICAL",
    source: "OutstandingAgent.findings",
    timestamp: "2026-09-01T09:00:00Z",
    explanation: "2 client(s) classified CRITICAL risk.",
    ...overrides,
  };
}

function makeStockAlert(overrides: Partial<StockAlert> = {}): StockAlert {
  return {
    type: "critical_stock",
    severity: "HIGH",
    source: "InventoryAgent.findings",
    timestamp: "2026-09-01T09:00:00Z",
    explanation: "3 product(s) at critical stock.",
    ...overrides,
  };
}

function makeQuotationSummary(overrides: Partial<QuotationIntelligenceSummary> = {}): QuotationIntelligenceSummary {
  return {
    total_quotations: 10,
    recent_quotations: [],
    draft_quotations: { status: "DATA_NOT_AVAILABLE", reason: "not tracked" },
    possible_duplicates: { count: 0, groups: [] },
    data_source: "quotation log",
    ...overrides,
  };
}

function makeFailure(overrides: Partial<FailureRecord> = {}): FailureRecord {
  return {
    failure_id: "f1",
    component: "orchestrator",
    workflow_id: null,
    event_id: null,
    agent: "outstanding_agent",
    error_type: "TIMEOUT",
    error_message: "Agent timed out.",
    timestamp: "2026-09-01T09:00:00Z",
    recoverable: true,
    retry_count: 1,
    ...overrides,
  };
}

function makeAutomationStatus(overrides: Partial<AutomationStatus> = {}): AutomationStatus {
  return {
    system_status: "healthy",
    checked_at: "2026-09-01T09:00:00Z",
    kill_switch: { active: false, history: [] },
    active_workflows: 0,
    failed_workflows: 0,
    recent_workflows: [],
    recent_failures: [],
    failure_summary: { total_failures: 0, by_component: {}, recoverable_count: 0, non_recoverable_count: 0 },
    circuit_breakers: {},
    event_rate_limits: {},
    last_activity: null,
    data_quality_summary: {},
    component_health: {} as AutomationStatus["component_health"],
    ...overrides,
  };
}

function makeApproval(overrides: Partial<ApprovalRecord> = {}): ApprovalRecord {
  return {
    approval_id: "a1",
    context: {
      candidate_id: "c1",
      event_id: "e1",
      recommended_action: "Review",
      reason: "1 data-source warning(s) attached — see insight.warnings",
      risk_level: "high",
      supporting_agents: ["outstanding_agent", "forecasting_agent"],
      data_quality: "MEDIUM",
      captured_at: "2026-09-01T09:00:00Z",
    },
    state: "pending",
    created_at: "2026-09-01T09:00:00Z",
    expires_at: null,
    reviewer: null,
    reviewer_role: null,
    reviewer_name: null,
    decision_reason: null,
    decided_at: null,
    executed_action_type: null,
    history: [],
    ...overrides,
  };
}

describe("outstandingAlertsToUnified / stockAlertsToUnified", () => {
  it("preserves the real severity, source, timestamp, and explanation verbatim", () => {
    const [unified] = outstandingAlertsToUnified([makeOutstandingAlert()]);
    expect(unified.category).toBe("outstanding");
    expect(unified.severity).toBe("CRITICAL");
    expect(unified.source).toBe("OutstandingAgent.findings");
    expect(unified.explanation).toBe("2 client(s) classified CRITICAL risk.");
    expect(unified.href).toBe("/outstanding");
  });

  it("stock alerts route to Stock Intelligence with the real severity", () => {
    const [unified] = stockAlertsToUnified([makeStockAlert()]);
    expect(unified.category).toBe("stock");
    expect(unified.severity).toBe("HIGH");
    expect(unified.href).toBe("/stock-intelligence");
  });

  it("the same underlying condition (same type+source) produces the same id every time", () => {
    const first = outstandingAlertsToUnified([makeOutstandingAlert()])[0];
    const second = outstandingAlertsToUnified([makeOutstandingAlert()])[0];
    expect(first.id).toBe(second.id);
  });
});

describe("quotationDuplicatesToUnified", () => {
  it("uses a fixed MEDIUM severity — never a computed risk score", () => {
    const summary = makeQuotationSummary({
      possible_duplicates: { count: 1, groups: [{ client: "ACME LTD", date: "2026-09-01", quote_nos: ["Q1", "Q2"], count: 2 }] },
    });
    const [unified] = quotationDuplicatesToUnified(summary);
    expect(unified.severity).toBe("MEDIUM");
    expect(unified.category).toBe("quotation");
    expect(unified.source).toBe("ACME LTD");
    expect(unified.explanation).toContain("Q1");
    expect(unified.explanation).toContain("Q2");
  });

  it("produces zero alerts when there are no duplicate groups", () => {
    expect(quotationDuplicatesToUnified(makeQuotationSummary())).toHaveLength(0);
  });
});

describe("automationAlertsToUnified", () => {
  it("maps a recoverable failure to HIGH and a non-recoverable one to CRITICAL — reusing the real `recoverable` field, never a fixed guess", () => {
    const status = makeAutomationStatus({
      recent_failures: [makeFailure({ recoverable: true, failure_id: "f1" }), makeFailure({ recoverable: false, failure_id: "f2", agent: "stock_intelligence" })],
    });
    const unified = automationAlertsToUnified(status);
    expect(unified.find((a) => a.source === "outstanding_agent")?.severity).toBe("HIGH");
    expect(unified.find((a) => a.source === "stock_intelligence")?.severity).toBe("CRITICAL");
  });

  it("surfaces an open circuit breaker as HIGH and half_open as MEDIUM, and never a closed one", () => {
    const breakers: Record<string, CircuitBreakerState> = {
      a: { name: "outstanding_agent", state: "open", consecutive_failures: 3, failure_threshold: 3, recovery_timeout_seconds: 30 },
      b: { name: "stock_agent", state: "half_open", consecutive_failures: 1, failure_threshold: 3, recovery_timeout_seconds: 30 },
      c: { name: "quotation_agent", state: "closed", consecutive_failures: 0, failure_threshold: 3, recovery_timeout_seconds: 30 },
    };
    const status = makeAutomationStatus({ circuit_breakers: breakers });
    const unified = automationAlertsToUnified(status);
    expect(unified.find((a) => a.source === "outstanding_agent")?.severity).toBe("HIGH");
    expect(unified.find((a) => a.source === "stock_agent")?.severity).toBe("MEDIUM");
    expect(unified.some((a) => a.source === "quotation_agent")).toBe(false);
  });
});

describe("discrepancyAlertsToUnified", () => {
  it("reuses the existing hasDataSourceDiscrepancy detection and the approval's own real risk_level — never a fixed severity", () => {
    const flagged = makeApproval({ approval_id: "flagged", context: { ...makeApproval().context, reason: "1 data-source warning(s) attached — see insight.warnings", risk_level: "critical" } });
    const clean = makeApproval({ approval_id: "clean", context: { ...makeApproval().context, reason: "Routine finding, no discrepancy." } });
    const unified = discrepancyAlertsToUnified([flagged, clean]);
    expect(unified).toHaveLength(1);
    expect(unified[0].category).toBe("data_quality");
    expect(unified[0].severity).toBe("CRITICAL");
    expect(unified[0].href).toBe("/approvals/flagged");
  });

  it("never fetches or references the Forecasting SQLite figure — only reshapes what the approval already carries", () => {
    const unified = discrepancyAlertsToUnified([makeApproval()]);
    expect(unified[0].explanation).not.toMatch(/2\.45 crore/i);
    expect(JSON.stringify(unified)).not.toMatch(/sqlite/i);
  });
});

// MASTER TASK v3, Part 5 — Data Accuracy wired into the Alert Center.
function makeDataAccuracyReport(overrides: Partial<DataAccuracyReport> = {}): DataAccuracyReport {
  return {
    status: "partial",
    risk_level: "high",
    summary: "Data accuracy check: 1 finding(s)",
    findings: [{ id: "data_accuracy:sales_month_mismatch:2026-06", type: "sales_month_mismatch", severity: "high", message: "2026-06: app shows Rs 2,223,255, Tally shows Rs 6,401,294." }],
    errors: [],
    checked_at: "2026-10-09T12:00:00Z",
    tally_connection: { status: "OK" },
    ...overrides,
  } as DataAccuracyReport;
}

function makeSmartStockItem(overrides: Partial<SmartStockItem> = {}): SmartStockItem {
  return {
    product_name: "Omega 35",
    current_stock: 0,
    status: "OUT_OF_STOCK",
    days_of_cover: 0,
    movement_classification: null,
    confidence: "HIGH",
    avg_daily_qty: 1.5,
    consumption_window_days: 90,
    distinct_sale_days_in_window: 20,
    lead_time_days: 14,
    lead_time_is_default: true,
    reorder_point: 21,
    reorder_qty: 30,
    pending_orders: { status: "DATA_NOT_AVAILABLE", reason: "not ingested" },
    seasonality: { status: "DATA_NOT_AVAILABLE", reason: "no prior year" },
    ...overrides,
  };
}

function makeSmartStockPlan(items: SmartStockItem[]): SmartStockPlan {
  return { status: "OK", data_as_of: "2026-10-05", service_item_count_excluded: 27, items, watch_count: 0, critical_count: 0, out_of_stock_count: items.length };
}

describe("smartStockAlertsToUnified — MASTER TASK v3 Item 8b", () => {
  it("OK items are never surfaced as alerts", () => {
    const plan = makeSmartStockPlan([makeSmartStockItem({ status: "OK", days_of_cover: 30 })]);
    expect(smartStockAlertsToUnified(plan)).toHaveLength(0);
  });

  it("OUT_OF_STOCK maps to CRITICAL severity, category smart_stock, and the /stock-intelligence href", () => {
    const plan = makeSmartStockPlan([makeSmartStockItem({ status: "OUT_OF_STOCK" })]);
    const unified = smartStockAlertsToUnified(plan);
    expect(unified).toHaveLength(1);
    expect(unified[0].severity).toBe("CRITICAL");
    expect(unified[0].category).toBe("smart_stock");
    expect(unified[0].href).toBe("/stock-intelligence");
    expect(unified[0].source).toBe("Omega 35");
    expect(unified[0].id).toBe("smart_stock:out_of_stock:omega-35");
  });

  it("CRITICAL and WATCH statuses map to HIGH and MEDIUM severity", () => {
    const plan = makeSmartStockPlan([
      makeSmartStockItem({ product_name: "Omega 65", status: "CRITICAL", days_of_cover: 2 }),
      makeSmartStockItem({ product_name: "Omega 95", status: "WATCH", days_of_cover: 6 }),
    ]);
    const unified = smartStockAlertsToUnified(plan);
    const bySource = Object.fromEntries(unified.map((a) => [a.source, a.severity]));
    expect(bySource["Omega 65"]).toBe("HIGH");
    expect(bySource["Omega 95"]).toBe("MEDIUM");
  });

  it("a DATA_NOT_AVAILABLE plan produces zero alerts, never an error", () => {
    expect(smartStockAlertsToUnified({ status: "DATA_NOT_AVAILABLE", reason: "no data-as-of date", items: [] })).toHaveLength(0);
  });
});

describe("dataAccuracyAlertsToUnified", () => {
  it("reshapes every finding verbatim, never inventing a severity", () => {
    const unified = dataAccuracyAlertsToUnified(makeDataAccuracyReport());
    expect(unified).toHaveLength(1);
    expect(unified[0].category).toBe("data_accuracy");
    expect(unified[0].severity).toBe("HIGH");
    expect(unified[0].explanation).toBe("2026-06: app shows Rs 2,223,255, Tally shows Rs 6,401,294.");
    expect(unified[0].href).toBe("/data-accuracy");
    expect(unified[0].timestamp).toBe("2026-10-09T12:00:00Z");
  });

  it("falls back to the finding's type for id when no id is present, never crashes", () => {
    const report = makeDataAccuracyReport({ findings: [{ type: "stock_mismatch", severity: "medium", message: "m" }] });
    const unified = dataAccuracyAlertsToUnified(report);
    expect(unified[0].id).toBe("data_accuracy:stock_mismatch");
  });

  it("an unrecognized severity falls back to MEDIUM, never a guessed CRITICAL", () => {
    const report = makeDataAccuracyReport({ findings: [{ type: "x", severity: "weird" as never, message: "m" }] });
    expect(dataAccuracyAlertsToUnified(report)[0].severity).toBe("MEDIUM");
  });

  it("zero findings produces zero alerts, not a fabricated placeholder", () => {
    expect(dataAccuracyAlertsToUnified(makeDataAccuracyReport({ findings: [] }))).toHaveLength(0);
  });
});

describe("dedupeAlerts", () => {
  it("collapses identical ids and keeps the first occurrence", () => {
    const a: UnifiedAlert = {
      id: "outstanding:x:y",
      category: "outstanding",
      severity: "HIGH",
      source: "y",
      timestamp: "t1",
      dataFreshness: "real",
      explanation: "first",
      recommendedAction: "r",
      href: "/outstanding",
      status: "ACTIVE",
    };
    const b = { ...a, explanation: "second (a later, duplicate fetch of the same condition)" };
    expect(dedupeAlerts([a, b])).toEqual([a]);
  });

  it("never produces unlimited duplicates for the same recurring condition across repeated calls", () => {
    const alerts = [makeOutstandingAlert(), makeOutstandingAlert(), makeOutstandingAlert()];
    expect(dedupeAlerts(outstandingAlertsToUnified(alerts))).toHaveLength(1);
  });
});

describe("groupAlertsBySeverity", () => {
  it("orders CRITICAL, HIGH, MEDIUM, LOW and omits empty severities", () => {
    const alerts = buildUnifiedAlerts({
      outstanding: [makeOutstandingAlert({ severity: "LOW", type: "a", source: "s1" }), makeOutstandingAlert({ severity: "CRITICAL", type: "b", source: "s2" })],
    });
    const groups = groupAlertsBySeverity(alerts);
    expect(groups.map((g) => g.severity)).toEqual(["CRITICAL", "LOW"]);
  });
});

describe("buildUnifiedAlerts", () => {
  it("omits a category entirely when its source is not provided (role not authorized) rather than showing an empty/fabricated section", () => {
    const alerts = buildUnifiedAlerts({ outstanding: [makeOutstandingAlert()] });
    expect(alerts.every((a) => a.category === "outstanding")).toBe(true);
  });

  it("combines all five sources when every one is provided", () => {
    const alerts = buildUnifiedAlerts({
      outstanding: [makeOutstandingAlert()],
      stock: [makeStockAlert()],
      quotation: makeQuotationSummary({ possible_duplicates: { count: 1, groups: [{ client: "X", date: "2026-09-01", quote_nos: ["Q1"], count: 1 }] } }),
      automation: makeAutomationStatus({ recent_failures: [makeFailure()] }),
      approvals: [makeApproval()],
    });
    const categories = new Set(alerts.map((a) => a.category));
    expect(categories).toEqual(new Set(["outstanding", "stock", "quotation", "automation", "data_quality"]));
  });

  it("includes sales when a sales source is provided (Phase 8)", () => {
    const alerts = buildUnifiedAlerts({ sales: { result: makeSalesResult(), generatedAt: "2026-09-05T09:00:00Z" } });
    expect(alerts.every((a) => a.category === "sales")).toBe(true);
  });
});

describe("buildAlertCenterSpokenSummary", () => {
  it("speaks an honest zero-alert message", () => {
    expect(buildAlertCenterSpokenSummary([])).toBe("No active alerts right now.");
  });

  it("speaks real counts by severity, never a fabricated figure", () => {
    const alerts = buildUnifiedAlerts({
      outstanding: [makeOutstandingAlert({ severity: "CRITICAL" }), makeOutstandingAlert({ severity: "HIGH", type: "b" })],
    });
    const spoken = buildAlertCenterSpokenSummary(alerts);
    expect(spoken).toContain("2 active alerts");
    expect(spoken).toContain("1 critical");
    expect(spoken).toContain("1 high");
  });
});

// ---------------------------------------------------------------------
// Smart Features Phase 8 — Sales Intelligence Alerts
// ---------------------------------------------------------------------
function makeSalesResult(overrides: Partial<SalesResult> = {}): SalesResult {
  return {
    status: "success",
    summary: "ok",
    data: {},
    findings: [],
    recommendations: [],
    risk_level: "low",
    errors: [],
    most_recent_day: { data_quality: "real", date: "2026-09-04", is_today: false, revenue: 500000, transaction_count: 5, freshness_warning: null, note: null },
    ...overrides,
  };
}

describe("salesAlertsToUnified", () => {
  it("reshapes a real SalesIntelligenceAgent finding verbatim — never a new threshold", () => {
    const sales = makeSalesResult({
      findings: [{ type: "monthly_revenue_drop", severity: "high", message: "Revenue dropped 22% month-over-month.", value: -22, threshold: -15 }],
    });
    const [alert] = salesAlertsToUnified(sales, "2026-09-05T09:00:00Z");
    expect(alert.category).toBe("sales");
    expect(alert.severity).toBe("HIGH");
    expect(alert.explanation).toBe("Revenue dropped 22% month-over-month.");
    expect(alert.source).toBe("SalesIntelligenceAgent.findings");
  });

  it("falls back to a disclosed MEDIUM severity for a missing/unexpected severity value — never guessed as CRITICAL", () => {
    const sales = makeSalesResult({ findings: [{ type: "customer_concentration", message: "Top client is 35% of revenue.", severity: undefined }] });
    const [alert] = salesAlertsToUnified(sales, "2026-09-05T09:00:00Z");
    expect(alert.severity).toBe("MEDIUM");
  });

  it("surfaces a real freshness_warning as its own alert with a fixed MEDIUM severity", () => {
    const sales = makeSalesResult({ most_recent_day: { ...makeSalesResult().most_recent_day, freshness_warning: "No sales recorded in 45 days." } });
    const alerts = salesAlertsToUnified(sales, "2026-09-05T09:00:00Z");
    const freshnessAlert = alerts.find((a) => a.id.includes("sales_data_freshness"));
    expect(freshnessAlert?.severity).toBe("MEDIUM");
    expect(freshnessAlert?.explanation).toBe("No sales recorded in 45 days.");
  });

  it("produces zero alerts when there are no findings and no freshness warning", () => {
    expect(salesAlertsToUnified(makeSalesResult(), "2026-09-05T09:00:00Z")).toHaveLength(0);
  });
});

// ---------------------------------------------------------------------
// Smart Features Phase 8 Part 3 — Alert Acknowledgement
// ---------------------------------------------------------------------
function makeAcknowledgement(overrides: Partial<AcknowledgementRecord> = {}): AcknowledgementRecord {
  return {
    alert_id: "outstanding:clients_at_critical_risk:outstandingagent.findings",
    explanation: "2 client(s) classified CRITICAL risk.",
    acknowledged_by: "priyanshu",
    role: "md",
    acknowledged_at: "2026-09-05T09:00:00Z",
    history: [{ event: "acknowledged", username: "priyanshu", role: "md", timestamp: "2026-09-05T09:00:00Z", explanation: "2 client(s) classified CRITICAL risk." }],
    ...overrides,
  };
}

describe("applyAcknowledgements", () => {
  it("marks a matching (id + explanation) alert as ACKNOWLEDGED", () => {
    const [alert] = outstandingAlertsToUnified([makeOutstandingAlert()]);
    const [result] = applyAcknowledgements([alert], [makeAcknowledgement()]);
    expect(result.status).toBe("ACKNOWLEDGED");
  });

  it("leaves an unrelated alert ACTIVE", () => {
    const [alert] = stockAlertsToUnified([makeStockAlert()]);
    const [result] = applyAcknowledgements([alert], [makeAcknowledgement()]);
    expect(result.status).toBe("ACTIVE");
  });

  it("never hides a NEW critical alert: a changed explanation on the same id reports ACTIVE again", () => {
    const [alert] = outstandingAlertsToUnified([makeOutstandingAlert({ explanation: "5 client(s) classified CRITICAL risk." })]);
    const [result] = applyAcknowledgements([alert], [makeAcknowledgement()]); // acknowledged explanation was for "2 client(s)..."
    expect(result.status).toBe("ACTIVE");
  });

  it("buildUnifiedAlerts applies acknowledgements automatically when provided", () => {
    const alerts = buildUnifiedAlerts({ outstanding: [makeOutstandingAlert()], acknowledgements: [makeAcknowledgement()] });
    expect(alerts[0].status).toBe("ACKNOWLEDGED");
  });

  it("every alert defaults to ACTIVE when no acknowledgements are supplied", () => {
    const alerts = buildUnifiedAlerts({ outstanding: [makeOutstandingAlert()] });
    expect(alerts[0].status).toBe("ACTIVE");
  });
});

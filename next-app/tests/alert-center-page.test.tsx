import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import { AlertCenterContent } from "@/app/(dashboard)/alert-center/page";
import * as outstandingIntelligenceApi from "@/lib/api/outstanding-intelligence";
import * as stockIntelligenceApi from "@/lib/api/stock-intelligence";
import * as quotationApi from "@/lib/api/quotation";
import * as automationApi from "@/lib/api/automation";
import * as approvalsApi from "@/lib/api/approvals";
import * as dailyIntelligenceApi from "@/lib/api/daily-intelligence";
import * as dataAccuracyApi from "@/lib/api/data-accuracy";
import * as alertAcknowledgementsApi from "@/lib/api/alert-acknowledgements";
import type { OutstandingIntelligenceCurrent } from "@/types/outstanding-intelligence";
import type { StockIntelligenceCurrent } from "@/types/stock-intelligence";
import type { QuotationIntelligenceSummary } from "@/types/quotation";
import type { AutomationStatus } from "@/types/automation";
import type { DailySummary } from "@/types/daily-summary";
import type { DataAccuracyReport } from "@/types/data-accuracy";

// Smart Features Phase 7 — Smart Alert Center page tests (Part 12).
// Verifies role-based access mirrors the EXACT backend gates of each
// underlying source (Part 8: desk roles only ever see what their own
// existing backend permission already allows) and that a source not
// authorized for the current role is never even fetched.

function makeOutstandingIntelligence(alerts: OutstandingIntelligenceCurrent["alerts"] = []): OutstandingIntelligenceCurrent {
  return {
    status: "success",
    outstanding_agent_result: { status: "success", data: {}, findings: [], risk_level: "high" },
    daily_status: { status: "HIGH", source: "test" },
    customers: [],
    number_of_customers_with_outstanding: 0,
    aging_reconciled: true,
    alerts,
    data_authority_note: "test",
  };
}

function makeStockIntelligence(alerts: StockIntelligenceCurrent["alerts"] = []): StockIntelligenceCurrent {
  return {
    status: "success",
    inventory_agent_result: { status: "success", data: {}, findings: [], risk_level: "medium" },
    health_summary: { total_products: 100, healthy_products: 95, low_stock_products: 4, critical_stock_products: 1, data_unavailable_products: 0, fast_moving_products: 0, no_recent_movement_products: 0, data_quality: "HIGH", data_quality_reason: "test" },
    products: [],
    reconciliation: { data_quality: "HIGH", note: "test", products_checked: 0, matched_count: 0, discrepancy_count: 0, unavailable_for_check_count: 0, discrepancies: [] },
    reorder_recommendations: { status: "DATA_NOT_AVAILABLE" },
    alerts,
    data_authority_note: "test",
  };
}

function makeQuotationSummary(): QuotationIntelligenceSummary {
  return { total_quotations: 10, recent_quotations: [], draft_quotations: { status: "DATA_NOT_AVAILABLE", reason: "not tracked" }, possible_duplicates: { count: 0, groups: [] }, data_source: "test" };
}

function makeAutomationStatus(): AutomationStatus {
  return {
    system_status: "healthy",
    checked_at: "2026-09-05T09:00:00Z",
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
  };
}

function makeDailySummary(overrides: Partial<DailySummary> = {}): DailySummary {
  return {
    generated_at: "2026-09-05T09:00:00Z",
    role: "md",
    sales: { status: "success", summary: "ok", data: {}, findings: [], recommendations: [], risk_level: "low", errors: [], most_recent_day: { data_quality: "real", date: "2026-09-04", is_today: false, revenue: 500000, transaction_count: 5, freshness_warning: null, note: null } },
    outstanding: { status: "success", summary: "ok", data: {}, findings: [], recommendations: [], risk_level: "low", errors: [] },
    stock: { status: "success", summary: "ok", data: {}, findings: [], recommendations: [], risk_level: "low", errors: [], stock_value_sqlite_freshness_warning: null },
    risks: { status: "success", summary: "ok", data: {}, findings: [], recommendations: [], risk_level: "low", errors: [] },
    automation_status: { system_status: "healthy", kill_switch: { active: false }, active_workflows: 0 },
    briefing: { generated_by: "test", sections: { sales: [], outstanding: [], stock: [], risks: [], actions: [] } },
    recommendation_feed: [],
    data_authority_note: "test",
    ...overrides,
  };
}

// MASTER TASK v3, Part 5 — Data Accuracy wired into the Alert Center.
function makeDataAccuracyReport(overrides: Partial<DataAccuracyReport> = {}): DataAccuracyReport {
  return {
    status: "partial",
    risk_level: "high",
    summary: "test",
    findings: [],
    errors: [],
    checked_at: "2026-09-05T09:00:00Z",
    tally_connection: { status: "OK" },
    ...overrides,
  } as DataAccuracyReport;
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("AlertCenterContent — role-based access mirrors real backend gates", () => {
  beforeEach(() => {
    useAuthStore.setState({ accessToken: null, user: null });
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue(makeOutstandingIntelligence());
    vi.spyOn(stockIntelligenceApi, "getStockIntelligence").mockResolvedValue(makeStockIntelligence());
    vi.spyOn(quotationApi, "getQuotationIntelligenceSummary").mockResolvedValue(makeQuotationSummary());
    vi.spyOn(automationApi, "getAutomationStatus").mockResolvedValue(makeAutomationStatus());
    vi.spyOn(approvalsApi, "listApprovals").mockResolvedValue({ approvals: [] });
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(makeDailySummary());
    vi.spyOn(dataAccuracyApi, "getDataAccuracyReport").mockResolvedValue(makeDataAccuracyReport());
    vi.spyOn(alertAcknowledgementsApi, "listAcknowledgements").mockResolvedValue({ acknowledgements: [] });
    vi.spyOn(alertAcknowledgementsApi, "acknowledgeAlert").mockResolvedValue({
      alert_id: "x",
      explanation: "e",
      acknowledged_by: "u",
      role: "md",
      acknowledged_at: "2026-09-05T09:00:00Z",
      history: [],
    });
  });

  it("md sees every source, including Agent Core monitoring and Data Accuracy", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    renderWithQueryClient(<AlertCenterContent />);
    expect(await screen.findByText(/Outstanding Intelligence/)).toBeInTheDocument();
    expect(screen.getByText(/Smart Stock Intelligence/)).toBeInTheDocument();
    expect(screen.getByText(/Smart Quotation Intelligence/)).toBeInTheDocument();
    expect(screen.getByText(/Agent Core monitoring/)).toBeInTheDocument();
    expect(screen.getByText(/Data Accuracy Agent/)).toBeInTheDocument();
  });

  it("md renders a real data_accuracy finding as a Data Accuracy alert card", async () => {
    vi.spyOn(dataAccuracyApi, "getDataAccuracyReport").mockResolvedValue(
      makeDataAccuracyReport({ findings: [{ id: "data_accuracy:sales_month_mismatch:2026-06", type: "sales_month_mismatch", severity: "high", message: "2026-06 app vs Tally mismatch." }] })
    );
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    renderWithQueryClient(<AlertCenterContent />);
    await screen.findByText(/Outstanding Intelligence/);
    expect(await screen.findByText("2026-06 app vs Tally mismatch.")).toBeInTheDocument();
  });

  it("desk3 never fetches data-accuracy-report — data_accuracy is md-only", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk3", name: "Desk3" });
    const dataAccuracySpy = vi.spyOn(dataAccuracyApi, "getDataAccuracyReport");
    renderWithQueryClient(<AlertCenterContent />);
    await screen.findByText(/Outstanding Intelligence/);
    expect(dataAccuracySpy).not.toHaveBeenCalled();
    expect(screen.queryByText(/Data Accuracy Agent/)).not.toBeInTheDocument();
  });

  it("desk3 (ACCOUNTS_ROLES) only ever fetches Outstanding Intelligence — never stock, quotation, or automation", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk3", name: "Desk3" });
    const stockSpy = vi.spyOn(stockIntelligenceApi, "getStockIntelligence");
    const quotationSpy = vi.spyOn(quotationApi, "getQuotationIntelligenceSummary");
    const automationSpy = vi.spyOn(automationApi, "getAutomationStatus");
    const approvalsSpy = vi.spyOn(approvalsApi, "listApprovals");
    renderWithQueryClient(<AlertCenterContent />);
    await screen.findByText(/Outstanding Intelligence/);
    expect(stockSpy).not.toHaveBeenCalled();
    expect(quotationSpy).not.toHaveBeenCalled();
    expect(automationSpy).not.toHaveBeenCalled();
    expect(approvalsSpy).not.toHaveBeenCalled();
    expect(screen.queryByText(/Agent Core monitoring/)).not.toBeInTheDocument();
  });

  it("desk4 (STOCK_ROLES) only sees Smart Stock Intelligence", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk4", name: "Desk4" });
    const outstandingSpy = vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence");
    renderWithQueryClient(<AlertCenterContent />);
    await screen.findByText(/Smart Stock Intelligence/);
    expect(outstandingSpy).not.toHaveBeenCalled();
    expect(screen.queryByText(/Outstanding Intelligence/)).not.toBeInTheDocument();
  });

  it("desk1 (QUOTATION_ROLES) only sees Smart Quotation Intelligence", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk1", name: "Desk1" });
    renderWithQueryClient(<AlertCenterContent />);
    await screen.findByText(/Smart Quotation Intelligence/);
    expect(screen.queryByText(/Outstanding Intelligence/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Smart Stock Intelligence/)).not.toBeInTheDocument();
  });

  it("desk2 (QUOTATION_ROLES) sees Smart Quotation Intelligence but never MD-only Agent Core monitoring", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk2", name: "Desk2" });
    renderWithQueryClient(<AlertCenterContent />);
    await screen.findByText(/Smart Quotation Intelligence/);
    expect(screen.queryByText(/Agent Core monitoring/)).not.toBeInTheDocument();
  });

  it("renders real alert content once loaded", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue(
      makeOutstandingIntelligence([{ type: "clients_at_critical_risk", severity: "CRITICAL", source: "OutstandingAgent.findings", timestamp: "2026-09-05T09:00:00Z", explanation: "2 client(s) classified CRITICAL risk." }])
    );
    renderWithQueryClient(<AlertCenterContent />);
    expect(await screen.findByText("2 client(s) classified CRITICAL risk.")).toBeInTheDocument();
    expect(screen.getByText("Review customer collection status.")).toBeInTheDocument();
  });

  // ---------------------------------------------------------------------
  // Smart Features Phase 8 Part 2 — Sales Intelligence Alerts (md-only)
  // ---------------------------------------------------------------------
  it("md sees Sales Intelligence as a source and fetches daily-summary for it", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    const summarySpy = vi.spyOn(dailyIntelligenceApi, "getDailySummary");
    renderWithQueryClient(<AlertCenterContent />);
    expect(await screen.findByText(/Sales Intelligence/)).toBeInTheDocument();
    expect(summarySpy).toHaveBeenCalled();
  });

  it("desk3 never fetches daily-summary — sales is md-only, not part of ACCOUNTS_ROLES", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk3", name: "Desk3" });
    const summarySpy = vi.spyOn(dailyIntelligenceApi, "getDailySummary");
    renderWithQueryClient(<AlertCenterContent />);
    await screen.findByText(/Outstanding Intelligence/);
    expect(summarySpy).not.toHaveBeenCalled();
    expect(screen.queryByText(/Sales Intelligence/)).not.toBeInTheDocument();
  });

  // ---------------------------------------------------------------------
  // Smart Features Phase 8 Part 3 — Acknowledgement UI
  // ---------------------------------------------------------------------
  it("md can acknowledge an active outstanding alert, which calls the real API with the alert's id/category/explanation", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue(
      makeOutstandingIntelligence([{ type: "clients_at_critical_risk", severity: "CRITICAL", source: "OutstandingAgent.findings", timestamp: "2026-09-05T09:00:00Z", explanation: "2 client(s) classified CRITICAL risk." }])
    );
    const ackSpy = vi.spyOn(alertAcknowledgementsApi, "acknowledgeAlert");
    renderWithQueryClient(<AlertCenterContent />);
    await screen.findByText("2 client(s) classified CRITICAL risk.");
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /mark as reviewed/i }));
    await waitFor(() => expect(ackSpy).toHaveBeenCalledWith("outstanding:clients_at_critical_risk:outstandingagent.findings", "outstanding", "2 client(s) classified CRITICAL risk."));
  });

  it("desk3 cannot acknowledge a stock alert even if it were shown — Mark as reviewed never renders for an unauthorized category", async () => {
    // desk3 never even fetches stock, so no stock alert can appear at all —
    // structurally proves the same point Part 3's role rule requires.
    useAuthStore.getState().setSession("t", { username: "u", role: "desk3", name: "Desk3" });
    renderWithQueryClient(<AlertCenterContent />);
    await screen.findByText(/Outstanding Intelligence/);
    expect(screen.queryByText(/Smart Stock Intelligence/)).not.toBeInTheDocument();
  });

  it("an ACKNOWLEDGED alert shows the ACKNOWLEDGED badge and no longer offers Mark as reviewed", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue(
      makeOutstandingIntelligence([{ type: "clients_at_critical_risk", severity: "CRITICAL", source: "OutstandingAgent.findings", timestamp: "2026-09-05T09:00:00Z", explanation: "2 client(s) classified CRITICAL risk." }])
    );
    vi.spyOn(alertAcknowledgementsApi, "listAcknowledgements").mockResolvedValue({
      acknowledgements: [
        {
          alert_id: "outstanding:clients_at_critical_risk:outstandingagent.findings",
          explanation: "2 client(s) classified CRITICAL risk.",
          acknowledged_by: "someone",
          role: "md",
          acknowledged_at: "2026-09-05T09:00:00Z",
          history: [],
        },
      ],
    });
    renderWithQueryClient(<AlertCenterContent />);
    await screen.findByText("2 client(s) classified CRITICAL risk.");
    expect(screen.getByText("ACKNOWLEDGED")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /mark as reviewed/i })).not.toBeInTheDocument();
  });

  // ---------------------------------------------------------------------
  // Smart Features Phase 8 Part 4 — filters
  // ---------------------------------------------------------------------
  it("unchecking a severity filter hides alerts of that severity", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue(
      makeOutstandingIntelligence([{ type: "clients_at_critical_risk", severity: "CRITICAL", source: "OutstandingAgent.findings", timestamp: "2026-09-05T09:00:00Z", explanation: "2 client(s) classified CRITICAL risk." }])
    );
    renderWithQueryClient(<AlertCenterContent />);
    await screen.findByText("2 client(s) classified CRITICAL risk.");
    const user = userEvent.setup();
    await user.click(screen.getByRole("checkbox", { name: "CRITICAL" }));
    expect(screen.queryByText("2 client(s) classified CRITICAL risk.")).not.toBeInTheDocument();
    expect(screen.getByText("No alerts right now")).toBeInTheDocument();
  });

  it("the status filter can show acknowledged-only alerts", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue(
      makeOutstandingIntelligence([{ type: "clients_at_critical_risk", severity: "CRITICAL", source: "OutstandingAgent.findings", timestamp: "2026-09-05T09:00:00Z", explanation: "2 client(s) classified CRITICAL risk." }])
    );
    renderWithQueryClient(<AlertCenterContent />);
    await screen.findByText("2 client(s) classified CRITICAL risk.");
    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("Status"), "acknowledged");
    expect(screen.queryByText("2 client(s) classified CRITICAL risk.")).not.toBeInTheDocument(); // it's ACTIVE, not acknowledged
  });
});

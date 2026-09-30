import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import { CommandCenterContent } from "@/app/(dashboard)/command-center/page";
import * as dailyIntelligenceApi from "@/lib/api/daily-intelligence";
import * as outstandingIntelligenceApi from "@/lib/api/outstanding-intelligence";
import * as stockIntelligenceApi from "@/lib/api/stock-intelligence";
import * as quotationApi from "@/lib/api/quotation";
import * as automationApi from "@/lib/api/automation";
import * as approvalsApi from "@/lib/api/approvals";
import * as dailySnapshotApi from "@/lib/api/daily-snapshot";
import * as alertAcknowledgementsApi from "@/lib/api/alert-acknowledgements";
import * as alertHistoryApi from "@/lib/api/alert-history";
import * as businessIntelligenceApi from "@/lib/api/business-intelligence";
import type { DailySummary } from "@/types/daily-summary";
import type { BusinessIntelligenceSummary } from "@/types/business-intelligence";
import type { OutstandingIntelligenceCurrent } from "@/types/outstanding-intelligence";
import type { StockIntelligenceCurrent } from "@/types/stock-intelligence";
import type { QuotationIntelligenceSummary } from "@/types/quotation";
import type { AutomationStatus } from "@/types/automation";
import type { DailyComparison } from "@/types/daily-snapshot";

// Smart Features Phase 7 — MD Daily Command Center page tests (Part 12).
// Every mocked response mirrors the real shape of an already-existing,
// already-authoritative endpoint — this page composes them, it never
// recomputes anything.

function makeDailySummary(overrides: Partial<DailySummary> = {}): DailySummary {
  return {
    generated_at: "2026-09-05T09:00:00Z",
    role: "md",
    sales: { status: "success", summary: "ok", data: {}, findings: [], recommendations: [], risk_level: "low", errors: [], most_recent_day: { data_quality: "real", date: "2026-09-04", is_today: false, revenue: 500000, transaction_count: 5, freshness_warning: null, note: null } },
    outstanding: { status: "success", summary: "ok", data: { total_outstanding: { data_quality: "real", source: "OutstandingAgent", total_outstanding: 17534732.53, overdue_count: 75 } }, findings: [], recommendations: [], risk_level: "high", errors: [] },
    stock: { status: "success", summary: "ok", data: { summary: { data_quality: "real", total_products: 100, low_stock: 4, out_of_stock: 1, categories: [] } }, findings: [], recommendations: [], risk_level: "medium", errors: [], stock_value_sqlite_freshness_warning: null },
    risks: { status: "success", summary: "ok", data: {}, findings: [], recommendations: [], risk_level: "low", errors: [] },
    automation_status: { system_status: "healthy", kill_switch: { active: false }, active_workflows: 0 },
    briefing: { generated_by: "Business Monitoring Agent", sections: { sales: ["Sales line."], outstanding: ["Outstanding line."], stock: ["Stock line."], risks: [], actions: [] } },
    recommendation_feed: [],
    data_authority_note: "Outstanding is shown exactly once, from the authoritative pipeline.",
    ...overrides,
  };
}

function makeOutstandingIntelligence(): OutstandingIntelligenceCurrent {
  return {
    status: "success",
    outstanding_agent_result: { status: "success", data: {}, findings: [], risk_level: "high" },
    daily_status: { status: "HIGH", source: "test" },
    customers: [],
    number_of_customers_with_outstanding: 0,
    aging_reconciled: true,
    alerts: [],
    data_authority_note: "test",
  };
}

function makeStockIntelligence(): StockIntelligenceCurrent {
  return {
    status: "success",
    inventory_agent_result: { status: "success", data: {}, findings: [], risk_level: "medium" },
    health_summary: { total_products: 100, healthy_products: 95, low_stock_products: 4, critical_stock_products: 1, data_unavailable_products: 0, fast_moving_products: 0, no_recent_movement_products: 0, data_quality: "HIGH", data_quality_reason: "test" },
    products: [],
    reconciliation: { data_quality: "HIGH", note: "test", products_checked: 0, matched_count: 0, discrepancy_count: 0, unavailable_for_check_count: 0, discrepancies: [] },
    reorder_recommendations: { status: "DATA_NOT_AVAILABLE" },
    alerts: [],
    data_authority_note: "test",
  };
}

function makeQuotationSummary(): QuotationIntelligenceSummary {
  return { total_quotations: 42, recent_quotations: [], draft_quotations: { status: "DATA_NOT_AVAILABLE", reason: "not tracked" }, possible_duplicates: { count: 0, groups: [] }, data_source: "test" };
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

const UNAVAILABLE_COMPARISON: DailyComparison = {
  status: "DATA_NOT_AVAILABLE",
  reason: "No daily snapshot has been captured yet.",
  latest_snapshot_date: null,
  previous_snapshot_date: null,
  comparisons: {
    outstanding: { status: "DATA_NOT_AVAILABLE" },
    sales: { status: "DATA_NOT_AVAILABLE" },
    low_stock: { status: "DATA_NOT_AVAILABLE" },
    out_of_stock: { status: "DATA_NOT_AVAILABLE" },
  },
};

function makeBusinessIntelligence(overrides: Partial<BusinessIntelligenceSummary> = {}): BusinessIntelligenceSummary {
  return {
    status: "OBSERVED",
    generated_at: "2026-09-05T09:00:00Z",
    insights: [],
    what_needs_attention: [],
    total_insights: 0,
    counts_by_category: {},
    counts_by_severity: {},
    data_quality_by_category: {},
    tally_status: "TALLY_NOT_CONNECTED",
    identity_summary: { verified_customers: 0, pending_identity_reviews: 0 },
    source_modules_used: [],
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("CommandCenterContent", () => {
  beforeEach(() => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(makeDailySummary());
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue(makeOutstandingIntelligence());
    vi.spyOn(stockIntelligenceApi, "getStockIntelligence").mockResolvedValue(makeStockIntelligence());
    vi.spyOn(quotationApi, "getQuotationIntelligenceSummary").mockResolvedValue(makeQuotationSummary());
    vi.spyOn(automationApi, "getAutomationStatus").mockResolvedValue(makeAutomationStatus());
    vi.spyOn(approvalsApi, "listApprovals").mockResolvedValue({ approvals: [] });
    vi.spyOn(dailySnapshotApi, "getDailyComparison").mockResolvedValue(UNAVAILABLE_COMPARISON);
    vi.spyOn(alertAcknowledgementsApi, "listAcknowledgements").mockResolvedValue({ acknowledgements: [] });
    vi.spyOn(alertAcknowledgementsApi, "acknowledgeAlert").mockResolvedValue({
      alert_id: "x",
      explanation: "e",
      acknowledged_by: "u",
      role: "md",
      acknowledged_at: "2026-09-05T09:00:00Z",
      history: [],
    });
    vi.spyOn(alertHistoryApi, "getAlertHistory").mockResolvedValue({
      records: [],
      meta: { activation_date: null, last_run_at: null, run_count: 0 },
      observation_gaps: [],
    });
    vi.spyOn(businessIntelligenceApi, "getBusinessIntelligence").mockResolvedValue(makeBusinessIntelligence());
  });

  it("shows loading skeletons before the daily summary resolves, never fabricated content", () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockReturnValue(new Promise(() => {}));
    renderWithQueryClient(<CommandCenterContent />);
    expect(screen.queryByText("Today's Business Status")).not.toBeInTheDocument();
  });

  it("shows an error state with retry when the daily summary fails", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockRejectedValue(new Error("down"));
    renderWithQueryClient(<CommandCenterContent />);
    expect(await screen.findByText(/Could not load the Daily Business Intelligence summary/)).toBeInTheDocument();
  });

  it("renders the real authoritative total outstanding figure — never a hardcoded ₹2.45 crore alternate", async () => {
    renderWithQueryClient(<CommandCenterContent />);
    await screen.findByText("Today's Business Status");
    expect(screen.getByText("₹1.75Cr")).toBeInTheDocument();
    expect(screen.queryByText(/2\.45/)).not.toBeInTheDocument();
  });

  it("shows an honest 'not available yet' comparison message rather than a fabricated change", async () => {
    renderWithQueryClient(<CommandCenterContent />);
    expect(await screen.findByText("No daily snapshot has been captured yet.")).toBeInTheDocument();
  });

  it("includes a genuinely new Quotation Summary metric not present on the existing dashboard card", async () => {
    renderWithQueryClient(<CommandCenterContent />);
    expect(await screen.findByText("Quotations on Record")).toBeInTheDocument();
    expect(screen.getByText("42")).toBeInTheDocument();
  });

  it("renders the Management Attention Panel with a real stock alert", async () => {
    vi.spyOn(stockIntelligenceApi, "getStockIntelligence").mockResolvedValue({
      ...makeStockIntelligence(),
      alerts: [{ type: "critical_stock", severity: "CRITICAL", source: "InventoryAgent.findings", timestamp: "2026-09-05T09:00:00Z", explanation: "1 product at critical stock." }],
    });
    renderWithQueryClient(<CommandCenterContent />);
    // Appears twice by design: once in "Top Priority Issues" (a preview of
    // the top few alerts) and once in the full Management Attention Panel
    // below it — same real alert, two intentionally different scopes.
    await screen.findAllByText("1 product at critical stock.");
    expect(screen.getAllByText("1 product at critical stock.").length).toBeGreaterThan(0);
  });

  it("shows an honest empty state in the attention panel when every source reports no alerts", async () => {
    renderWithQueryClient(<CommandCenterContent />);
    expect(await screen.findByText("No alerts right now")).toBeInTheDocument();
  });

  // ---------------------------------------------------------------------
  // Smart Features Phase 8 Part 5 — Command Center improvements
  // ---------------------------------------------------------------------
  it("shows Top Priority Issues as a real preview of the same alerts, not a separate calculation", async () => {
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue({
      ...makeOutstandingIntelligence(),
      alerts: [{ type: "clients_at_critical_risk", severity: "CRITICAL", source: "OutstandingAgent.findings", timestamp: "2026-09-05T09:00:00Z", explanation: "2 client(s) classified CRITICAL risk." }],
    });
    renderWithQueryClient(<CommandCenterContent />);
    expect(await screen.findByText("Top Priority Issues")).toBeInTheDocument();
    expect(screen.getAllByText("2 client(s) classified CRITICAL risk.").length).toBeGreaterThan(0);
  });

  // Phase 12, Part 6 — Top 5 Business Risks: up to 5 real alerts, never
  // padded with filler when fewer exist.
  it("shows at most 5 real Top Priority Issues, never more, never padded", async () => {
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue({
      ...makeOutstandingIntelligence(),
      // Distinct `type` per alert — buildUnifiedAlerts derives each alert's
      // id from type+source (mirroring agent_core's own event-deduplication
      // identity), so alerts sharing a type are correctly treated as the
      // same real finding, not 7 separate ones.
      alerts: Array.from({ length: 7 }, (_, i) => ({
        type: `distinct_finding_type_${i + 1}`,
        severity: "CRITICAL" as const,
        source: "OutstandingAgent.findings",
        timestamp: "2026-09-05T09:00:00Z",
        explanation: `Distinct real alert #${i + 1}`,
      })),
    });
    renderWithQueryClient(<CommandCenterContent />);
    const heading = await screen.findByText("Top Priority Issues");
    const card = heading.closest("div")?.parentElement;
    expect(card).not.toBeNull();
    const items = card!.querySelectorAll("ul > li");
    expect(items.length).toBe(5);
  });

  it("shows fewer than 5 Top Priority Issues when fewer real alerts exist — never fabricates filler", async () => {
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue({
      ...makeOutstandingIntelligence(),
      alerts: [{ type: "clients_at_critical_risk", severity: "CRITICAL", source: "OutstandingAgent.findings", timestamp: "2026-09-05T09:00:00Z", explanation: "Only one real alert." }],
    });
    renderWithQueryClient(<CommandCenterContent />);
    const heading = await screen.findByText("Top Priority Issues");
    const card = heading.closest("div")?.parentElement;
    expect(card).not.toBeNull();
    const items = card!.querySelectorAll("ul > li");
    expect(items.length).toBe(1);
  });

  it("shows real Acknowledged vs Active counts", async () => {
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue({
      ...makeOutstandingIntelligence(),
      alerts: [{ type: "clients_at_critical_risk", severity: "CRITICAL", source: "OutstandingAgent.findings", timestamp: "2026-09-05T09:00:00Z", explanation: "2 client(s) classified CRITICAL risk." }],
    });
    renderWithQueryClient(<CommandCenterContent />);
    expect(await screen.findByText("(1 active, 0 acknowledged)")).toBeInTheDocument();
  });

  it("honestly reports New Alerts Since Previous Snapshot as not available rather than fabricating a diff", async () => {
    renderWithQueryClient(<CommandCenterContent />);
    expect(await screen.findByText("New Alerts Since Previous Snapshot")).toBeInTheDocument();
    expect(screen.getByText(/daily snapshots record business metrics, not a historical log of past alerts/)).toBeInTheDocument();
  });

  it("shows a real Sales Attention Summary finding from SalesIntelligenceAgent", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(
      makeDailySummary({
        sales: {
          ...makeDailySummary().sales,
          findings: [{ type: "monthly_revenue_drop", severity: "high", message: "Revenue dropped 22% month-over-month." }],
        },
      })
    );
    renderWithQueryClient(<CommandCenterContent />);
    expect(await screen.findByText("Sales Attention Summary")).toBeInTheDocument();
    // Also legitimately appears in Top Priority Issues and the Management
    // Attention Panel — same real finding, three intentionally different
    // scopes (see the analogous stock-alert duplication test above).
    expect(screen.getAllByText("Revenue dropped 22% month-over-month.").length).toBeGreaterThan(0);
  });

  it("shows the Data Quality Summary with real per-source quality badges", async () => {
    renderWithQueryClient(<CommandCenterContent />);
    expect(await screen.findByText("Data Quality Summary")).toBeInTheDocument();
    expect(screen.getAllByText("HIGH DATA QUALITY").length).toBeGreaterThan(0);
  });

  it("shows real System / Agent Health from AutomationStatus", async () => {
    renderWithQueryClient(<CommandCenterContent />);
    expect(await screen.findByText("System / Agent Health")).toBeInTheDocument();
    expect(screen.getByText("HEALTHY")).toBeInTheDocument();
    expect(screen.getByText("ENABLED")).toBeInTheDocument();
  });

  it("can acknowledge an alert directly from the Management Attention Panel", async () => {
    vi.spyOn(stockIntelligenceApi, "getStockIntelligence").mockResolvedValue({
      ...makeStockIntelligence(),
      alerts: [{ type: "critical_stock", severity: "CRITICAL", source: "InventoryAgent.findings", timestamp: "2026-09-05T09:00:00Z", explanation: "1 product at critical stock." }],
    });
    const ackSpy = vi.spyOn(alertAcknowledgementsApi, "acknowledgeAlert");
    const { default: userEvent } = await import("@testing-library/user-event");
    renderWithQueryClient(<CommandCenterContent />);
    await screen.findAllByText("1 product at critical stock.");
    const user = userEvent.setup();
    const [button] = screen.getAllByRole("button", { name: /mark as reviewed/i });
    await user.click(button);
    expect(ackSpy).toHaveBeenCalledWith("stock:critical_stock:inventoryagent.findings", "stock", "1 product at critical stock.");
  });

  // ---------------------------------------------------------------------
  // Smart Features Phase 9 Part F — Historical Intelligence
  // ---------------------------------------------------------------------
  it("shows the honest 'currently being collected' message before the scheduler's first run — never fabricated history", async () => {
    renderWithQueryClient(<CommandCenterContent />);
    expect(await screen.findByText("Historical Intelligence")).toBeInTheDocument();
    expect(screen.getByText(/History is currently being collected/)).toBeInTheDocument();
  });

  it("shows real Persistent Issues, Recently Resolved, and Reappearing Issues once history exists", async () => {
    vi.spyOn(alertHistoryApi, "getAlertHistory").mockResolvedValue({
      records: [
        {
          alert_id: "outstanding:x:y",
          category: "outstanding",
          type: "clients_at_critical_risk",
          source: "OutstandingAgent.findings",
          severity: "HIGH",
          explanation: "Persistent outstanding issue.",
          first_seen_at: "2026-08-01T00:00:00Z",
          last_seen_at: "2026-09-05T00:00:00Z",
          status: "ACTIVE",
          history: [{ event: "first_seen", timestamp: "2026-08-01T00:00:00Z" }],
          acknowledgement_status: "ACTIVE",
          acknowledgement: null,
        },
        {
          alert_id: "stock:a:b",
          category: "stock",
          type: "critical_stock",
          source: "InventoryAgent.findings",
          severity: "CRITICAL",
          explanation: "Recently resolved stock issue.",
          first_seen_at: "2026-09-01T00:00:00Z",
          last_seen_at: "2026-09-04T00:00:00Z",
          status: "RESOLVED",
          history: [{ event: "first_seen", timestamp: "2026-09-01T00:00:00Z" }, { event: "resolved", timestamp: new Date().toISOString() }],
          acknowledgement_status: "ACTIVE",
          acknowledgement: null,
        },
        {
          alert_id: "quotation:a:b",
          category: "quotation",
          type: "possible_duplicate",
          source: "ACME LTD",
          severity: "MEDIUM",
          explanation: "Reappearing quotation duplicate.",
          first_seen_at: "2026-08-15T00:00:00Z",
          last_seen_at: "2026-09-05T00:00:00Z",
          status: "ACTIVE",
          history: [
            { event: "first_seen", timestamp: "2026-08-15T00:00:00Z" },
            { event: "resolved", timestamp: "2026-08-20T00:00:00Z" },
            { event: "reactivated", timestamp: "2026-08-25T00:00:00Z" },
          ],
          acknowledgement_status: "ACTIVE",
          acknowledgement: null,
        },
      ],
      meta: { activation_date: "2026-08-01T00:00:00Z", last_run_at: "2026-09-05T07:00:00Z", run_count: 40 },
      observation_gaps: [],
    });
    renderWithQueryClient(<CommandCenterContent />);
    expect(await screen.findByText(/Persistent outstanding issue/)).toBeInTheDocument();
    expect(screen.getByText(/Recently resolved stock issue/)).toBeInTheDocument();
    // Appears in both Persistent Issues (it's ACTIVE) and Reappearing
    // Issues (it has a genuine reactivation) — same real record, two
    // intentionally different scopes, same pattern as Phase 8's alert
    // duplication tests above.
    expect(screen.getAllByText(/Reappearing quotation duplicate/).length).toBeGreaterThan(0);
  });

  // ---------------------------------------------------------------------
  // Phase 37 — Unified Business Intelligence integration
  // ---------------------------------------------------------------------
  it("renders the Unified Business Intelligence section with real counts and a linked attention item", async () => {
    vi.spyOn(businessIntelligenceApi, "getBusinessIntelligence").mockResolvedValue(
      makeBusinessIntelligence({
        total_insights: 1,
        counts_by_category: { OUTSTANDING_CASH_ATTENTION: 1 },
        counts_by_severity: { HIGH: 1 },
        what_needs_attention: [
          {
            insight_id: "iss_0000000000000004",
            issue_key: "category=OUTSTANDING_CASH_ATTENTION|issue_type=HIGH_OVERDUE_AMOUNT",
            category: "OUTSTANDING_CASH_ATTENTION",
            title: "High Overdue Amount",
            summary: "Rs 5,00,000 is outstanding in the 90+ day aging buckets.",
            severity: "HIGH",
            source_modules: ["OutstandingAgent"],
            evidence: {},
            calculation_reason: "OutstandingAgent.overdue_analysis",
            data_quality: "SUFFICIENT",
            generated_at: "2026-09-05T09:00:00Z",
          },
        ],
      })
    );
    renderWithQueryClient(<CommandCenterContent />);
    expect(await screen.findByText("Rs 5,00,000 is outstanding in the 90+ day aging buckets.")).toBeInTheDocument();
    expect(screen.getByText("TALLY NOT CONNECTED")).toBeInTheDocument();
  });

  it("shows an honest empty What Needs Attention state when Business Intelligence has no insights", async () => {
    renderWithQueryClient(<CommandCenterContent />);
    expect(await screen.findByText("No attention items right now.")).toBeInTheDocument();
  });
});

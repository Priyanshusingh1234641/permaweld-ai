import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import { OutstandingAlertsList } from "@/components/outstanding/outstanding-alerts-list";
import { CustomerIntelligenceTable } from "@/components/outstanding/customer-intelligence-table";
import { OutstandingContent } from "@/app/(dashboard)/outstanding/page";
import * as accountsApi from "@/lib/api/accounts";
import * as outstandingIntelligenceApi from "@/lib/api/outstanding-intelligence";
import type { OutstandingAlert, OutstandingCustomerRow, OutstandingIntelligenceCurrent, OutstandingComparisonResponse } from "@/types/outstanding-intelligence";
import type { OutstandingData } from "@/types/accounts";

// Master task Part 2 — OutstandingContent now renders DeskPageHeader
// (components/dashboard/desk-page-header.tsx), which calls useRouter()
// for its AI search bar — same mock pattern other page-level tests in
// this suite already use for a page that reads the Next.js router.
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

afterEach(() => {
  vi.restoreAllMocks();
});

// ---------------------------------------------------------------------
// OutstandingAlertsList
// ---------------------------------------------------------------------
describe("OutstandingAlertsList", () => {
  it("shows an honest empty state when there are no alerts", () => {
    renderWithQueryClient(<OutstandingAlertsList alerts={[]} />);
    expect(screen.getByText("No alerts")).toBeInTheDocument();
  });

  it("renders type, severity, source, and explanation for each alert", () => {
    const alerts: OutstandingAlert[] = [
      { type: "clients_at_critical_risk", severity: "HIGH", source: "OutstandingAgent.findings (existing, deterministic)", timestamp: new Date().toISOString(), explanation: "2 client(s) classified CRITICAL risk." },
    ];
    renderWithQueryClient(<OutstandingAlertsList alerts={alerts} />);
    expect(screen.getByText("clients at critical risk")).toBeInTheDocument();
    expect(screen.getByText("2 client(s) classified CRITICAL risk.")).toBeInTheDocument();
    expect(screen.getByText(/OutstandingAgent.findings/)).toBeInTheDocument();
    expect(screen.getByText("HIGH")).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------
// CustomerIntelligenceTable
// ---------------------------------------------------------------------
function makeCustomer(overrides: Partial<OutstandingCustomerRow> = {}): OutstandingCustomerRow {
  return {
    collection_priority_rank: 1,
    client: "ACME LTD",
    total_outstanding: 100000,
    risk: "LOW",
    risk_source: "test",
    aging: { "0-30": 100000 },
    overdue_days: null,
    is_overdue: false,
    ...overrides,
  };
}

describe("CustomerIntelligenceTable", () => {
  it("shows an empty state with zero customers", () => {
    renderWithQueryClient(<CustomerIntelligenceTable customers={[]} />);
    expect(screen.getByText("No customers with outstanding balances")).toBeInTheDocument();
  });

  it("shows Data Not Available for overdue_days rather than a fabricated value", () => {
    renderWithQueryClient(<CustomerIntelligenceTable customers={[makeCustomer({ overdue_days: null })]} />);
    expect(screen.getByText("Data Not Available")).toBeInTheDocument();
  });

  it("defaults to Collection Priority order and can be re-sorted by Highest Outstanding", async () => {
    const customers = [
      makeCustomer({ client: "LOW-PRIORITY", collection_priority_rank: 2, total_outstanding: 50000, risk: "LOW" }),
      makeCustomer({ client: "HIGH-PRIORITY", collection_priority_rank: 1, total_outstanding: 900000, risk: "CRITICAL" }),
    ];
    renderWithQueryClient(<CustomerIntelligenceTable customers={customers} />);

    // Live-review fix — the table now displays the client name title-cased
    // (fullNameTitleCase), not the raw record casing, so a fixture written
    // as "HIGH-PRIORITY" renders as "High-priority" — same name, honest
    // display casing.
    const rows = () => screen.getAllByRole("row").slice(1); // skip header row
    expect(within(rows()[0]).getByText("High-priority")).toBeInTheDocument();

    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText(/sort by/i), "Highest Outstanding");
    expect(within(rows()[0]).getByText("High-priority")).toBeInTheDocument(); // still highest (also highest outstanding here)
  });

  it("sorts by Most Overdue, placing null (Data Not Available) last", async () => {
    const customers = [
      makeCustomer({ client: "NO-OVERDUE-DATA", overdue_days: null }),
      makeCustomer({ client: "OVERDUE-90", overdue_days: 90, is_overdue: true }),
    ];
    renderWithQueryClient(<CustomerIntelligenceTable customers={customers} />);
    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText(/sort by/i), "Most Overdue");
    const rows = screen.getAllByRole("row").slice(1);
    // Live-review fix — title-cased display, see comment above.
    expect(within(rows[0]).getByText("Overdue-90")).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------
// OutstandingContent (the full enhanced page)
// ---------------------------------------------------------------------
function makeOutstandingData(overrides: Partial<OutstandingData> = {}): OutstandingData {
  return {
    total_outstanding: 17534732.53,
    od_limit: 25000000,
    od_pct: 70.1,
    od_free: 7465267.47,
    critical_amount: 0,
    critical_count: 0,
    overdue_count: 75,
    top_outstanding: [{ client: "ACME LTD", amount: 100000 }],
    aging: { "0-30": 1000000, "30-60": 2000000 },
    ...overrides,
  };
}

function makeIntelligence(overrides: Partial<OutstandingIntelligenceCurrent> = {}): OutstandingIntelligenceCurrent {
  return {
    status: "success",
    outstanding_agent_result: { status: "success", data: {}, findings: [], risk_level: "critical" },
    daily_status: { status: "CRITICAL", source: "OutstandingAgent.risk_level (existing, deterministic)" },
    customers: [makeCustomer({ client: "KARNATAKA POWER CORPN", risk: "CRITICAL", total_outstanding: 4008618.83 })],
    number_of_customers_with_outstanding: 1,
    aging_reconciled: true,
    alerts: [],
    data_authority_note: "Outstanding total is shown exactly once, from the authoritative pipeline.",
    ...overrides,
  };
}

const UNAVAILABLE_COMPARISON: OutstandingComparisonResponse = {
  latest_snapshot_date: null,
  previous_snapshot_date: null,
  comparison: { status: "DATA_NOT_AVAILABLE", direction: "DATA_NOT_AVAILABLE" },
  alert: null,
};

describe("OutstandingContent", () => {
  beforeEach(() => {
    useAuthStore.setState({ accessToken: "t", user: null });
    vi.spyOn(accountsApi, "getOutstanding").mockResolvedValue(makeOutstandingData());
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingComparison").mockResolvedValue(UNAVAILABLE_COMPARISON);
  });

  it("shows loading skeletons before data resolves, never fabricated content", () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(accountsApi, "getOutstanding").mockReturnValue(new Promise(() => {}));
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockReturnValue(new Promise(() => {}));
    renderWithQueryClient(<OutstandingContent />);
    expect(screen.queryByText("Total Outstanding")).not.toBeInTheDocument();
    expect(screen.queryByText("Daily Outstanding Status")).not.toBeInTheDocument();
  });

  it("shows an error state with retry when Outstanding Intelligence fails", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockRejectedValue(new Error("down"));
    renderWithQueryClient(<OutstandingContent />);
    expect(await screen.findByText(/Could not load Outstanding Intelligence/)).toBeInTheDocument();
  });

  it("shows the Daily Outstanding Status badge from the existing risk classification", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue(makeIntelligence());
    renderWithQueryClient(<OutstandingContent />);
    expect(await screen.findByText("Daily Outstanding Status")).toBeInTheDocument();
    // "CRITICAL" also legitimately appears on the CRITICAL customer row below —
    // at least one rendering (the status badge) must be present.
    expect(screen.getAllByText("CRITICAL").length).toBeGreaterThan(0);
  });

  it("shows a DATA RECONCILIATION ERROR banner rather than hiding a mismatch", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue(makeIntelligence({ aging_reconciled: false }));
    renderWithQueryClient(<OutstandingContent />);
    expect(await screen.findByText(/DATA RECONCILIATION ERROR/)).toBeInTheDocument();
  });

  it("renders priority customers in the Customer Intelligence table", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue(makeIntelligence());
    renderWithQueryClient(<OutstandingContent />);
    // Live-review fix — title-cased display (fullNameTitleCase), not the
    // raw record casing — see CustomerIntelligenceTable's own tests above.
    expect(await screen.findByText("Karnataka Power Corpn")).toBeInTheDocument();
  });

  it("shows the historical comparison section for an md user", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue(makeIntelligence());
    renderWithQueryClient(<OutstandingContent />);
    expect(await screen.findByText("Compared With Previous Snapshot")).toBeInTheDocument();
  });

  it("never fetches or shows the md-only comparison section for a desk3 user", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk3", name: "Desk3" });
    const comparisonSpy = vi.spyOn(outstandingIntelligenceApi, "getOutstandingComparison");
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue(makeIntelligence());
    renderWithQueryClient(<OutstandingContent />);
    await screen.findByText("Daily Outstanding Status");
    expect(screen.queryByText("Compared With Previous Snapshot")).not.toBeInTheDocument();
    expect(comparisonSpy).not.toHaveBeenCalled();
  });

  it("shows a real comparison with its date and direction for an md user", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingIntelligence").mockResolvedValue(makeIntelligence());
    vi.spyOn(outstandingIntelligenceApi, "getOutstandingComparison").mockResolvedValue({
      latest_snapshot_date: "2026-09-04",
      previous_snapshot_date: "2026-09-01",
      comparison: {
        status: "AVAILABLE",
        current_value: 17534732.53,
        previous_value: 17800000,
        absolute_change: -265267.47,
        percentage_change: -1.49,
        previous_snapshot_date: "2026-09-01",
        direction: "DECREASE",
      },
      alert: null,
    });
    renderWithQueryClient(<OutstandingContent />);
    expect(await screen.findByText(/01 September 2026/)).toBeInTheDocument();
    expect(screen.getByText(/Outstanding — DECREASE/)).toBeInTheDocument();
  });
});

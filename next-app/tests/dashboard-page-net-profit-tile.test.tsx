import { describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { DashboardContent } from "@/app/(dashboard)/dashboard/page";

// MASTER TASK v3, Item 7 (2026-11-10) — net profit appears on the MD
// dashboard ONLY once the current period's P&L is accountant-confirmed.
// Every hook DashboardContent uses is mocked to minimal, valid, empty-
// state data so this test isolates exactly the one thing it checks —
// the conditional Net Profit tile — the same way
// purchase-history-page.test.tsx isolates its own page's content.

const EMPTY_QUERY = { data: undefined, isLoading: false, isError: false, refetch: vi.fn() };

vi.mock("@/hooks/use-overview", () => ({
  useOverview: () => ({
    data: { total_revenue: 1000, total_outstanding: 0, total_billed: 0, total_collected: 0, tender_value: 0, total_tenders: 0, po_received: 0, year: "2026-27" },
    isLoading: false,
    isError: false,
  }),
  useOverviewHistory: () => [],
  useOverviewYears: () => ({ data: { years: ["2026-27"] } }),
}));
vi.mock("@/hooks/use-automation-status", () => ({
  useAutomationStatus: () => ({ data: { recent_failures: [] } }),
}));
vi.mock("@/hooks/use-approvals", () => ({
  useApprovals: () => ({ data: { approvals: [] } }),
}));
vi.mock("@/hooks/use-tender", () => ({
  useSavedTenders: () => ({ data: { rows: [] } }),
}));
vi.mock("@/hooks/use-outstanding-intelligence", () => ({
  useOutstandingIntelligence: () => ({ data: { customers: [], tally_data_as_of: null }, isLoading: false, isError: false }),
}));
vi.mock("@/hooks/use-stock-intelligence", () => ({
  useStockIntelligence: () => ({ data: { products: [] }, isLoading: false, isError: false }),
}));
vi.mock("@/hooks/use-daily-snapshot", () => ({
  useSnapshotHistory: () => ({ data: { snapshots: [] } }),
}));

const mockUsePl = vi.fn();
vi.mock("@/hooks/use-accounts", () => ({
  usePl: () => mockUsePl(),
}));

describe("DashboardContent — net profit tile (Item 7)", () => {
  it("never renders a Net Profit tile while the period is PROVISIONAL", () => {
    mockUsePl.mockReturnValue({ ...EMPTY_QUERY, data: { status: "PROVISIONAL", net_profit: 500, np_margin: 5, period: "2026-27" } });
    renderWithQueryClient(<DashboardContent />);
    expect(screen.queryByText("Net Profit")).not.toBeInTheDocument();
  });

  it("never renders a Net Profit tile when the P&L query has no data yet", () => {
    mockUsePl.mockReturnValue({ ...EMPTY_QUERY, data: undefined });
    renderWithQueryClient(<DashboardContent />);
    expect(screen.queryByText("Net Profit")).not.toBeInTheDocument();
  });

  it("renders the Net Profit tile once the period is ACCOUNTANT_CONFIRMED", () => {
    mockUsePl.mockReturnValue({
      ...EMPTY_QUERY,
      data: { status: "ACCOUNTANT_CONFIRMED", net_profit: 2546213, np_margin: 43.9, period: "2026-27" },
    });
    renderWithQueryClient(<DashboardContent />);
    expect(screen.getByText("Net Profit")).toBeInTheDocument();
    expect(screen.getByText(/2026-27 accountant-confirmed/i)).toBeInTheDocument();
  });
});

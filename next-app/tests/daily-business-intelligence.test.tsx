import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { DailyBusinessIntelligenceCard } from "@/components/dashboard/daily-business-intelligence";
import * as dailyIntelligenceApi from "@/lib/api/daily-intelligence";
import * as snapshotApi from "@/lib/api/daily-snapshot";
import type { DailySummary } from "@/types/daily-summary";
import type { DailyComparison } from "@/types/daily-snapshot";

// Smart Features Phase 1 (Daily Business Intelligence) + Phase 2 (Compared
// With Previous Snapshot section). Mocks the API layer only, exercising the
// real hooks + component rendering, matching the pattern
// kill-switch-panel.test.tsx / discrepancy-warning.test.tsx already use.

const UNAVAILABLE_COMPARISON: DailyComparison = {
  status: "DATA_NOT_AVAILABLE",
  reason: "Only one snapshot exists — a historical comparison requires at least two.",
  latest_snapshot_date: "2026-09-04",
  previous_snapshot_date: null,
  comparisons: {
    outstanding: { status: "DATA_NOT_AVAILABLE" },
    sales: { status: "DATA_NOT_AVAILABLE" },
    low_stock: { status: "DATA_NOT_AVAILABLE" },
    out_of_stock: { status: "DATA_NOT_AVAILABLE" },
  },
};

beforeEach(() => {
  // Every test in this file renders the card, which now also fetches the
  // Phase 2 comparison — default to the honest "not enough history yet"
  // shape so pre-existing Phase 1 assertions are unaffected; individual
  // tests below override this to exercise the AVAILABLE case.
  vi.spyOn(snapshotApi, "getDailyComparison").mockResolvedValue(UNAVAILABLE_COMPARISON);
});

afterEach(() => {
  vi.restoreAllMocks();
});

function makeSummary(overrides: Partial<DailySummary> = {}): DailySummary {
  return {
    generated_at: new Date().toISOString(),
    role: "md",
    sales: {
      status: "success",
      summary: "ok",
      data: {
        sales_summary: {
          data_quality: "real",
          total_revenue: 331692173,
          total_transactions: 3309,
          date_range: { from: "2022-04-01", to: "2026-06-10" },
        },
      },
      findings: [],
      recommendations: [],
      risk_level: "low",
      errors: [],
      most_recent_day: {
        data_quality: "real",
        date: "2026-06-10",
        is_today: false,
        revenue: 30230,
        transaction_count: 2,
        note: "Most recent recorded sales day is 2026-06-10, not today.",
      },
    },
    outstanding: {
      status: "success",
      summary: "ok",
      data: {
        total_outstanding: {
          data_quality: "real",
          source: "smart_accounts.calculate_outstanding_analysis()",
          total_outstanding: 17534732.53,
          overdue_count: 75,
        },
        trend_analysis: { status: "DATA_NOT_AVAILABLE", reason: "No historical snapshot exists." },
      },
      findings: [],
      recommendations: [],
      risk_level: "high",
      errors: [],
    },
    stock: {
      status: "success",
      summary: "ok",
      data: {
        summary: { data_quality: "real", total_products: 140, low_stock: 44, out_of_stock: 25, categories: [] },
      },
      findings: [],
      recommendations: [],
      risk_level: "medium",
      errors: [],
      stock_value_sqlite_freshness_warning: "data/permaweld.db was last modified 61 days ago.",
    },
    risks: { status: "success", summary: "ok", data: {}, findings: [], recommendations: [], risk_level: "low", errors: [] },
    automation_status: { system_status: "healthy", kill_switch: { active: false }, active_workflows: 0, failed_workflows: 0 },
    briefing: {
      generated_by: "deterministic template composition (not an LLM call)",
      sections: {
        sales: ["Most recent recorded sales (2026-06-10): Rs 30,230 across 2 transaction(s)."],
        outstanding: [
          "Total outstanding (authoritative): Rs 17,534,733 across 75 overdue account(s).",
          "Change since yesterday: DATA NOT AVAILABLE (no historical snapshot exists yet).",
        ],
        stock: ["140 products tracked; 44 low stock, 25 out of stock."],
        risks: ["No high-severity findings today."],
        actions: ["No specific actions recommended today."],
      },
    },
    recommendation_feed: [],
    data_authority_note: "Outstanding total is shown exactly once, from the authoritative pipeline.",
    ...overrides,
  };
}

describe("DailyBusinessIntelligenceCard", () => {
  it("shows a loading skeleton before data resolves", () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockReturnValue(new Promise(() => {}));
    renderWithQueryClient(<DailyBusinessIntelligenceCard />);
    expect(screen.getByText("Daily Business Intelligence")).toBeInTheDocument();
    // No metric values yet — the skeleton renders, not fabricated numbers.
    expect(screen.queryByText("Total Outstanding")).not.toBeInTheDocument();
  });

  it("shows an error state with a retry action when the fetch fails", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockRejectedValue(new Error("network down"));
    renderWithQueryClient(<DailyBusinessIntelligenceCard />);
    expect(await screen.findByText(/Could not load Daily Business Intelligence/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /retry/i })).toBeInTheDocument();
  });

  it("renders the authoritative outstanding total once real data resolves", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(makeSummary());
    renderWithQueryClient(<DailyBusinessIntelligenceCard />);
    expect(await screen.findByText("Total Outstanding")).toBeInTheDocument();
    // Both the metric tile (compact "₹1.75Cr") and the briefing bullet
    // (full "Rs 17,534,733") independently trace to the same real number —
    // at least one rendering of it must be present.
    expect(screen.getAllByText(/17,534,733|1,75,34,733|₹1\.75Cr/).length).toBeGreaterThan(0);
  });

  it('labels a non-today sales figure as "Most Recent Sales", not "Today\'s Sales"', async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(makeSummary());
    renderWithQueryClient(<DailyBusinessIntelligenceCard />);
    expect(await screen.findByText("Most Recent Sales")).toBeInTheDocument();
    expect(screen.queryByText("Today's Sales")).not.toBeInTheDocument();
  });

  it('labels a same-day sales figure as "Today\'s Sales"', async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(
      makeSummary({
        sales: {
          ...makeSummary().sales,
          most_recent_day: { data_quality: "real", date: "today", is_today: true, revenue: 5000, transaction_count: 1 },
        },
      })
    );
    renderWithQueryClient(<DailyBusinessIntelligenceCard />);
    expect(await screen.findByText("Today's Sales")).toBeInTheDocument();
  });

  it("surfaces the stale stock-value freshness warning distinctly from the live REAL badge", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(makeSummary());
    renderWithQueryClient(<DailyBusinessIntelligenceCard />);
    await screen.findByText("Total Outstanding");
    expect(screen.getByText("REAL")).toBeInTheDocument();
    expect(screen.getByText("STALE")).toBeInTheDocument();
    expect(screen.getByText(/last modified 61 days ago/)).toBeInTheDocument();
  });

  it("shows the change-since-yesterday gap honestly rather than fabricating a trend", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(makeSummary());
    renderWithQueryClient(<DailyBusinessIntelligenceCard />);
    expect(await screen.findByText(/Change since yesterday: DATA NOT AVAILABLE/)).toBeInTheDocument();
  });

  it("never claims to be an LLM-generated briefing", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(makeSummary());
    renderWithQueryClient(<DailyBusinessIntelligenceCard />);
    expect(await screen.findByText(/not an LLM call/)).toBeInTheDocument();
  });

  it("shows Data Not Available for the historical comparison when only one snapshot exists (Smart Features Phase 2)", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(makeSummary());
    renderWithQueryClient(<DailyBusinessIntelligenceCard />);
    expect(await screen.findByText("Compared With Previous Snapshot")).toBeInTheDocument();
    expect(screen.getByText(/Only one snapshot exists/)).toBeInTheDocument();
  });

  it("renders a real historical comparison with its comparison date when two snapshots exist (Smart Features Phase 2)", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(makeSummary());
    vi.spyOn(snapshotApi, "getDailyComparison").mockResolvedValue({
      status: "AVAILABLE",
      latest_snapshot_date: "2026-09-04",
      previous_snapshot_date: "2026-09-01",
      comparisons: {
        outstanding: { status: "AVAILABLE", current_value: 17534732.53, previous_value: 17800000, absolute_change: -265267.47, percentage_change: -1.49, previous_snapshot_date: "2026-09-01" },
        sales: { status: "DATA_NOT_AVAILABLE", reason: "no new sales data exists to compare" },
        low_stock: { status: "AVAILABLE", current_value: 44, previous_value: 44, absolute_change: 0, percentage_change: 0, previous_snapshot_date: "2026-09-01" },
        out_of_stock: { status: "AVAILABLE", current_value: 25, previous_value: 25, absolute_change: 0, percentage_change: 0, previous_snapshot_date: "2026-09-01" },
      },
    });

    renderWithQueryClient(<DailyBusinessIntelligenceCard />);
    expect(await screen.findByText("Outstanding Change")).toBeInTheDocument();
    expect(screen.getByText(/01 September 2026/)).toBeInTheDocument();
    expect(screen.getByText(/no new sales data exists to compare/)).toBeInTheDocument();
  });
});

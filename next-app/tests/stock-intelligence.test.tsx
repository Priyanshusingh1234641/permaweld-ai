import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { StockAlertsList } from "@/components/stock/stock-alerts-list";
import { ProductStockTable } from "@/components/stock/product-stock-table";
import { StockReconciliationTable } from "@/components/stock/stock-reconciliation-table";
import { StockHealthSummaryCard } from "@/components/stock/stock-health-summary-card";
import { StockReorderRecommendationsCard } from "@/components/stock/stock-reorder-recommendations-card";
import { DispatchTrendsCard } from "@/components/stock/dispatch-trends-card";
import { StockIntelligenceContent } from "@/app/(dashboard)/stock-intelligence/page";
import * as stockIntelligenceApi from "@/lib/api/stock-intelligence";
import type { StockAlert, StockComparisonResponse, StockIntelligenceCurrent, StockProductRow, StockReconciliation, StockReorderRecommendations, DispatchConsumptionTrends } from "@/types/stock-intelligence";

afterEach(() => {
  vi.restoreAllMocks();
});

// ---------------------------------------------------------------------
describe("StockAlertsList", () => {
  it("shows an honest empty state with zero alerts", () => {
    renderWithQueryClient(<StockAlertsList alerts={[]} />);
    expect(screen.getByText("No alerts")).toBeInTheDocument();
  });

  it("renders type, severity, source, and explanation", () => {
    const alerts: StockAlert[] = [
      { type: "out_of_stock_high", severity: "HIGH", source: "InventoryAgent.findings (existing, deterministic)", timestamp: new Date().toISOString(), explanation: "25 products are fully out of stock." },
    ];
    renderWithQueryClient(<StockAlertsList alerts={alerts} />);
    expect(screen.getByText("out of stock high")).toBeInTheDocument();
    expect(screen.getByText("25 products are fully out of stock.")).toBeInTheDocument();
    expect(screen.getByText(/InventoryAgent.findings/)).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------
function makeProduct(overrides: Partial<StockProductRow> = {}): StockProductRow {
  return {
    product: "Omega 22",
    category: "OMEGA",
    unit: "5 KGS",
    current_stock: 65,
    opening_stock: 65,
    verified_dispatched_qty: 0,
    stock_status: "HEALTHY",
    movement_classification: "NO RECENT MOVEMENT",
    data_source: { current_stock: "REAL", opening_stock: "REAL", dispatched_qty: "REAL" },
    ...overrides,
  };
}

describe("ProductStockTable", () => {
  it("shows an empty state with zero products", () => {
    renderWithQueryClient(<ProductStockTable products={[]} />);
    expect(screen.getByText("No products found")).toBeInTheDocument();
  });

  it("shows Data Not Available for a missing current_stock rather than 0", () => {
    renderWithQueryClient(<ProductStockTable products={[makeProduct({ current_stock: null, stock_status: "DATA UNAVAILABLE" })]} />);
    expect(screen.getByText("Data Not Available")).toBeInTheDocument();
  });

  it("defaults to Lowest Stock First and can re-sort to Highest Stock First", async () => {
    const products = [makeProduct({ product: "HIGH", current_stock: 900 }), makeProduct({ product: "LOW", current_stock: 2, stock_status: "LOW STOCK" })];
    renderWithQueryClient(<ProductStockTable products={products} />);
    const rows = () => screen.getAllByRole("row").slice(1);
    expect(within(rows()[0]).getByText("LOW")).toBeInTheDocument();

    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText(/sort by/i), "Highest Stock First");
    expect(within(rows()[0]).getByText("HIGH")).toBeInTheDocument();
  });

  it("filters by search text across product and category", async () => {
    const products = [makeProduct({ product: "Omega 22", category: "OMEGA" }), makeProduct({ product: "CTRL Kit", category: "CTRL" })];
    renderWithQueryClient(<ProductStockTable products={products} />);
    const user = userEvent.setup();
    await user.type(screen.getByPlaceholderText(/search product or category/i), "ctrl");
    expect(screen.queryByText("Omega 22")).not.toBeInTheDocument();
    expect(screen.getByText("CTRL Kit")).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------
function makeReconciliation(overrides: Partial<StockReconciliation> = {}): StockReconciliation {
  return {
    data_quality: "real",
    note: "This check compares the entered Balance against Opening minus Verified Dispatched.",
    products_checked: 140,
    matched_count: 121,
    discrepancy_count: 19,
    unavailable_for_check_count: 0,
    discrepancies: [],
    ...overrides,
  };
}

describe("StockReconciliationTable", () => {
  it("shows a clean empty state when there are no discrepancies", () => {
    renderWithQueryClient(<StockReconciliationTable reconciliation={makeReconciliation({ discrepancy_count: 0 })} />);
    expect(screen.getByText("No discrepancies")).toBeInTheDocument();
  });

  it("shows discrepancy rows without silently correcting the actual value", () => {
    const reconciliation = makeReconciliation({
      discrepancies: [{ product: "Omega 77", expected_stock: -15, actual_current_stock: 435, difference: 450, status: "DISCREPANCY DETECTED", source_used: "test", data_quality: "real" }],
    });
    renderWithQueryClient(<StockReconciliationTable reconciliation={reconciliation} />);
    expect(screen.getByText("Omega 77")).toBeInTheDocument();
    expect(screen.getByText("435")).toBeInTheDocument(); // actual current stock, unmodified
    expect(screen.getByText("DISCREPANCY DETECTED")).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------
describe("StockHealthSummaryCard", () => {
  it("renders the reused HIGH/MEDIUM/LOW data quality badge with its reason", () => {
    renderWithQueryClient(
      <StockHealthSummaryCard
        summary={{
          total_products: 140,
          healthy_products: 71,
          low_stock_products: 44,
          critical_stock_products: 25,
          data_unavailable_products: 0,
          fast_moving_products: 10,
          no_recent_movement_products: 124,
          data_quality: "MEDIUM",
          data_quality_reason: "Mixes real/current data with stale data (stock_value (SQLite)).",
        }}
      />
    );
    expect(screen.getByText("MEDIUM DATA QUALITY")).toBeInTheDocument();
    expect(screen.getByText(/Mixes real\/current data/)).toBeInTheDocument();
    expect(screen.getByText("140")).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------
describe("StockReorderRecommendationsCard", () => {
  it("shows DATA NOT AVAILABLE when the backend reports no candidates possible", () => {
    renderWithQueryClient(<StockReorderRecommendationsCard data={{ status: "DATA_NOT_AVAILABLE" }} />);
    expect(screen.getByText(/No reorder candidates available/)).toBeInTheDocument();
    expect(screen.getByText(/DATA NOT AVAILABLE/)).toBeInTheDocument();
  });

  it("renders strong and weak candidates without any action button (read-only)", () => {
    const data: StockReorderRecommendations = {
      data_quality: "derived",
      definition: "STRONG: out of stock AND has real recent dispatch activity.",
      strong_candidates: ["Omega 22", "CTRL Kit"],
      weak_candidates: ["TLV Base"],
    };
    renderWithQueryClient(<StockReorderRecommendationsCard data={data} />);
    expect(screen.getByText("Omega 22")).toBeInTheDocument();
    expect(screen.getByText("CTRL Kit")).toBeInTheDocument();
    expect(screen.getByText("TLV Base")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("shows an honest 'none right now' when a candidate list is empty", () => {
    const data: StockReorderRecommendations = {
      data_quality: "derived",
      definition: "test",
      strong_candidates: [],
      weak_candidates: [],
    };
    renderWithQueryClient(<StockReorderRecommendationsCard data={data} />);
    expect(screen.getAllByText("None right now.")).toHaveLength(2);
  });
});

// ---------------------------------------------------------------------
describe("DispatchTrendsCard", () => {
  it("shows DATA NOT AVAILABLE when no dispatch log data exists", () => {
    renderWithQueryClient(<DispatchTrendsCard data={{ status: "DATA_NOT_AVAILABLE", reason: "no dispatch log found" }} />);
    expect(screen.getByText(/DATA NOT AVAILABLE/)).toBeInTheDocument();
    expect(screen.getByText(/no dispatch log found/)).toBeInTheDocument();
  });

  it("renders classified products and excludes unavailable ones from the list", () => {
    const data: DispatchConsumptionTrends = {
      data_quality: "real",
      coverage_note: "test coverage",
      weekly_totals: [{ week_starting: "2026-04-06", total_qty: 100 }],
      products: [
        { product: "Omega 77", data_quality: "real", trend: "DECREASING", earlier_half_qty: 380, recent_half_qty: 70, distinct_dispatch_dates: 18 },
        { product: "Omega 65", data_quality: "real", trend: "INCREASING", earlier_half_qty: 40, recent_half_qty: 55, distinct_dispatch_dates: 5 },
        { product: "Rare Product", status: "DATA_NOT_AVAILABLE", reason: "Only 1 recorded dispatch date." },
      ],
    };
    renderWithQueryClient(<DispatchTrendsCard data={data} />);
    expect(screen.getByText("Omega 77")).toBeInTheDocument();
    expect(screen.getByText("DECREASING")).toBeInTheDocument();
    expect(screen.getByText("Omega 65")).toBeInTheDocument();
    expect(screen.getByText("INCREASING")).toBeInTheDocument();
    expect(screen.queryByText("Rare Product")).not.toBeInTheDocument();
    expect(screen.getByText("2026-04-06")).toBeInTheDocument();
  });

  it("shows an honest message when no product can be classified", () => {
    const data: DispatchConsumptionTrends = {
      data_quality: "real",
      coverage_note: "test",
      weekly_totals: [],
      products: [{ product: "Rare Product", status: "DATA_NOT_AVAILABLE", reason: "Only 1 recorded dispatch date." }],
    };
    renderWithQueryClient(<DispatchTrendsCard data={data} />);
    expect(screen.getByText(/No product currently has enough recorded dispatch dates/)).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------
function makeCurrent(overrides: Partial<StockIntelligenceCurrent> = {}): StockIntelligenceCurrent {
  return {
    status: "success",
    inventory_agent_result: { status: "success", data: {}, findings: [], risk_level: "high" },
    health_summary: {
      total_products: 140,
      healthy_products: 71,
      low_stock_products: 44,
      critical_stock_products: 25,
      data_unavailable_products: 0,
      fast_moving_products: 10,
      no_recent_movement_products: 124,
      data_quality: "MEDIUM",
      data_quality_reason: "test",
    },
    products: [makeProduct()],
    reconciliation: makeReconciliation(),
    reorder_recommendations: { status: "DATA_NOT_AVAILABLE" },
    alerts: [],
    data_authority_note: "Current stock and opening stock are read directly from the live Excel stock source.",
    ...overrides,
  };
}

const UNAVAILABLE_COMPARISON: StockComparisonResponse = {
  latest_snapshot_date: null,
  previous_snapshot_date: null,
  aggregate: { low_stock: { status: "DATA_NOT_AVAILABLE" }, out_of_stock: { status: "DATA_NOT_AVAILABLE" } },
  per_product: { status: "DATA_NOT_AVAILABLE", reason: "Fewer than two snapshots exist.", products_increased_count: 0, products_decreased_count: 0, major_changes: [] },
};

describe("StockIntelligenceContent", () => {
  it("shows a loading state before data resolves", () => {
    vi.spyOn(stockIntelligenceApi, "getStockIntelligence").mockReturnValue(new Promise(() => {}));
    vi.spyOn(stockIntelligenceApi, "getStockComparison").mockResolvedValue(UNAVAILABLE_COMPARISON);
    vi.spyOn(stockIntelligenceApi, "getDispatchConsumptionTrends").mockResolvedValue({ status: "DATA_NOT_AVAILABLE", reason: "test" });
    renderWithQueryClient(<StockIntelligenceContent />);
    expect(screen.queryByText("Stock Health Summary")).not.toBeInTheDocument();
  });

  it("shows an error state with retry on failure", async () => {
    vi.spyOn(stockIntelligenceApi, "getStockIntelligence").mockRejectedValue(new Error("down"));
    vi.spyOn(stockIntelligenceApi, "getStockComparison").mockResolvedValue(UNAVAILABLE_COMPARISON);
    vi.spyOn(stockIntelligenceApi, "getDispatchConsumptionTrends").mockResolvedValue({ status: "DATA_NOT_AVAILABLE", reason: "test" });
    renderWithQueryClient(<StockIntelligenceContent />);
    expect(await screen.findByText(/Could not load Smart Stock Intelligence/)).toBeInTheDocument();
  });

  it("renders the health summary and alerts on the Overview tab by default", async () => {
    vi.spyOn(stockIntelligenceApi, "getStockIntelligence").mockResolvedValue(makeCurrent());
    vi.spyOn(stockIntelligenceApi, "getStockComparison").mockResolvedValue(UNAVAILABLE_COMPARISON);
    vi.spyOn(stockIntelligenceApi, "getDispatchConsumptionTrends").mockResolvedValue({ status: "DATA_NOT_AVAILABLE", reason: "test" });
    renderWithQueryClient(<StockIntelligenceContent />);
    expect(await screen.findByText("Stock Health Summary")).toBeInTheDocument();
    expect(screen.getByText("No alerts")).toBeInTheDocument();
  });

  it("shows the product table on the Products tab", async () => {
    vi.spyOn(stockIntelligenceApi, "getStockIntelligence").mockResolvedValue(makeCurrent());
    vi.spyOn(stockIntelligenceApi, "getStockComparison").mockResolvedValue(UNAVAILABLE_COMPARISON);
    vi.spyOn(stockIntelligenceApi, "getDispatchConsumptionTrends").mockResolvedValue({ status: "DATA_NOT_AVAILABLE", reason: "test" });
    renderWithQueryClient(<StockIntelligenceContent />);
    await screen.findByText("Stock Health Summary");
    const user = userEvent.setup();
    await user.click(screen.getByRole("tab", { name: "Products" }));
    expect(screen.getByText("Omega 22")).toBeInTheDocument();
  });

  it("shows honest DATA NOT AVAILABLE historical comparison when fewer than two snapshots exist", async () => {
    vi.spyOn(stockIntelligenceApi, "getStockIntelligence").mockResolvedValue(makeCurrent());
    vi.spyOn(stockIntelligenceApi, "getStockComparison").mockResolvedValue(UNAVAILABLE_COMPARISON);
    vi.spyOn(stockIntelligenceApi, "getDispatchConsumptionTrends").mockResolvedValue({ status: "DATA_NOT_AVAILABLE", reason: "test" });
    renderWithQueryClient(<StockIntelligenceContent />);
    await screen.findByText("Stock Health Summary");
    const user = userEvent.setup();
    await user.click(screen.getByRole("tab", { name: "Historical Comparison" }));
    expect(await screen.findByText("Fewer than two snapshots exist.")).toBeInTheDocument();
  });

  it("shows real per-product increases and decreases when available", async () => {
    vi.spyOn(stockIntelligenceApi, "getStockIntelligence").mockResolvedValue(makeCurrent());
    vi.spyOn(stockIntelligenceApi, "getStockComparison").mockResolvedValue({
      latest_snapshot_date: "2026-09-04",
      previous_snapshot_date: "2026-09-01",
      aggregate: {
        low_stock: { status: "AVAILABLE", current_value: 44, previous_value: 46, absolute_change: -2, percentage_change: -4.3, previous_snapshot_date: "2026-09-01" },
        out_of_stock: { status: "AVAILABLE", current_value: 25, previous_value: 25, absolute_change: 0, percentage_change: 0, previous_snapshot_date: "2026-09-01" },
      },
      per_product: {
        status: "AVAILABLE",
        reason: null,
        products_increased_count: 1,
        products_decreased_count: 1,
        major_changes: [{ product: "Omega 85", previous_stock: 150, current_stock: 560, change: 410 }],
      },
    });
    vi.spyOn(stockIntelligenceApi, "getDispatchConsumptionTrends").mockResolvedValue({ status: "DATA_NOT_AVAILABLE", reason: "test" });
    renderWithQueryClient(<StockIntelligenceContent />);
    await screen.findByText("Stock Health Summary");
    const user = userEvent.setup();
    await user.click(screen.getByRole("tab", { name: "Historical Comparison" }));
    expect(await screen.findByText(/01 September 2026/)).toBeInTheDocument();
    expect(screen.getByText("Omega 85")).toBeInTheDocument();
  });

  it("shows the dispatch consumption trends tab with real classified products", async () => {
    vi.spyOn(stockIntelligenceApi, "getStockIntelligence").mockResolvedValue(makeCurrent());
    vi.spyOn(stockIntelligenceApi, "getStockComparison").mockResolvedValue(UNAVAILABLE_COMPARISON);
    vi.spyOn(stockIntelligenceApi, "getDispatchConsumptionTrends").mockResolvedValue({
      data_quality: "real",
      coverage_note: "Based on the full available Dispatch Log range: 2026-04-01 to 2026-06-26.",
      trend_classification_rule: "test rule",
      weekly_totals: [{ week_starting: "2026-04-06", total_qty: 30 }],
      products: [
        { product: "Omega 77", data_quality: "real", trend: "DECREASING", earlier_half_qty: 380, recent_half_qty: 70, distinct_dispatch_dates: 18 },
        { product: "Rare Product", status: "DATA_NOT_AVAILABLE", reason: "Only 1 recorded dispatch date." },
      ],
    });
    renderWithQueryClient(<StockIntelligenceContent />);
    await screen.findByText("Stock Health Summary");
    const user = userEvent.setup();
    await user.click(screen.getByRole("tab", { name: "Consumption Trends" }));
    expect(await screen.findByText("Omega 77")).toBeInTheDocument();
    expect(screen.getByText("DECREASING")).toBeInTheDocument();
    expect(screen.queryByText("Rare Product")).not.toBeInTheDocument();
  });
});

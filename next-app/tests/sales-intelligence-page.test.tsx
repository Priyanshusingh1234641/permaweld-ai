import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { TopProductsCard } from "@/components/sales/top-products-card";
import { ProductTrendsCard } from "@/components/sales/product-trends-card";
import { SalesIntelligenceContent } from "@/app/(dashboard)/sales-intelligence/page";
import * as salesIntelligenceApi from "@/lib/api/sales-intelligence";
import type { ProductTrendsResult, TopProductsResult } from "@/types/sales-intelligence";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("TopProductsCard", () => {
  it("shows an honest empty state when unavailable", () => {
    renderWithQueryClient(<TopProductsCard data={{ status: "DATA_NOT_AVAILABLE" }} />);
    expect(screen.getByText("No product revenue data")).toBeInTheDocument();
  });

  it("renders ranked products with real revenue figures", () => {
    const data: TopProductsResult = {
      data_quality: "real",
      top_products: [
        { product: "Omega 22", revenue: 500000 },
        { product: "CTRL Kit", revenue: 300000 },
      ],
    };
    renderWithQueryClient(<TopProductsCard data={data} />);
    expect(screen.getByText("Omega 22")).toBeInTheDocument();
    expect(screen.getByText("CTRL Kit")).toBeInTheDocument();
  });
});

describe("ProductTrendsCard", () => {
  it("shows an honest empty state when unavailable", () => {
    renderWithQueryClient(<ProductTrendsCard data={{ status: "DATA_NOT_AVAILABLE", reason: "test reason" }} />);
    expect(screen.getByText(/Product sales trends unavailable/)).toBeInTheDocument();
    expect(screen.getByText(/test reason/)).toBeInTheDocument();
  });

  it("renders classified products with the compared-years coverage note", () => {
    const data: ProductTrendsResult = {
      data_quality: "real",
      compared_years: { from: "2024-25", to: "2025-26" },
      excluded_still_accumulating_years: ["2026-27"],
      coverage_note: "Compares fiscal years 2024-25 and 2025-26.",
      products: [
        { product: "Product A", data_quality: "real", trend: "INCREASING", "revenue_2024-25": 100, "revenue_2025-26": 200 },
        { product: "Product B", data_quality: "real", trend: "DECREASING", "revenue_2024-25": 200, "revenue_2025-26": 100 },
      ],
    };
    renderWithQueryClient(<ProductTrendsCard data={data} />);
    expect(screen.getByText("Product A")).toBeInTheDocument();
    expect(screen.getByText("INCREASING")).toBeInTheDocument();
    expect(screen.getByText("Product B")).toBeInTheDocument();
    expect(screen.getByText("DECREASING")).toBeInTheDocument();
    expect(screen.getByText(/Compares fiscal years 2024-25 and 2025-26/)).toBeInTheDocument();
  });
});

describe("SalesIntelligencePage", () => {
  it("renders both cards once data resolves", async () => {
    vi.spyOn(salesIntelligenceApi, "getProductSalesIntelligence").mockResolvedValue({
      data: {
        top_products: { data_quality: "real", top_products: [{ product: "Omega 22", revenue: 500000 }] },
        product_trends: { status: "DATA_NOT_AVAILABLE", reason: "test" },
      },
    });
    renderWithQueryClient(<SalesIntelligenceContent />);
    expect(await screen.findByText("Top-Selling Products")).toBeInTheDocument();
    expect(screen.getByText("Product Sales Trends")).toBeInTheDocument();
    expect(screen.getByText("Omega 22")).toBeInTheDocument();
  });

  it("shows an error state with retry on failure", async () => {
    vi.spyOn(salesIntelligenceApi, "getProductSalesIntelligence").mockRejectedValue(new Error("down"));
    renderWithQueryClient(<SalesIntelligenceContent />);
    expect(await screen.findByText(/Could not load Sales Intelligence/)).toBeInTheDocument();
  });
});

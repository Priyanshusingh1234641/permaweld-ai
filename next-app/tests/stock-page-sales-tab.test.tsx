import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import StockPage from "@/app/(dashboard)/stock/page";
import * as stockApi from "@/lib/api/stock";
import type { StockSummary } from "@/types/inventory";

// Phase 98 — the "Sales" tab (Import Sales/Dispatch Excel) is visible only
// to roles that already have sales-writing authority (SALES_ROLES = md,
// desk1 — the same roles POST /data-entry/sales already requires),
// independent of STOCK_ROLES (md, desk4) which gate the page itself.
//
// Confirmed Dispatch Stock Ledger directive — the "Dispatch Review" tab
// added alongside it is the mirror image: visible only to STOCK_ROLES
// (md, desk4 — the same authority the pre-existing manual POST
// /stock/dispatch already requires), since confirming a dispatch is a
// stock-write action. A desk1 (Sales Team) user can import sales rows but
// must not see or reach the confirm action; a desk4 (Stock Manager) gets
// no new SALES_ROLES authority just because both tabs now live on the
// same page.

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn() }),
}));

function makeSummary(): StockSummary {
  return { total_products: 10, low_stock: 1, out_of_stock: 0, total_value: 0, categories: {} };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("StockPage — Sales tab RBAC (Phase 98)", () => {
  beforeEach(() => {
    vi.spyOn(stockApi, "getStockSummary").mockResolvedValue(makeSummary());
  });

  it("md sees Overview, Sales, and Dispatch Review tabs", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    renderWithQueryClient(<StockPage />);
    expect(await screen.findByRole("tab", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Sales" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Dispatch Review" })).toBeInTheDocument();
  });

  it("desk1 (Sales Team) sees Overview and Sales but NOT Dispatch Review", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk1", name: "Sales" });
    renderWithQueryClient(<StockPage />);
    expect(await screen.findByRole("tab", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Sales" })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Dispatch Review" })).not.toBeInTheDocument();
  });

  it("desk4 (Stock Manager) sees Overview and Dispatch Review but NOT the Sales tab", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk4", name: "Stock" });
    renderWithQueryClient(<StockPage />);
    expect(await screen.findByRole("tab", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Dispatch Review" })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Sales" })).not.toBeInTheDocument();
  });
});

// MASTER TASK v3, Stock Manager Excel ingestion STEP 2 — the "Stock
// report: <date>" freshness badge, sourced from get_stock_summary()'s
// new quantity_freshness field.
describe("StockPage — stock report freshness badge", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows the real freshness badge label and status when the backend provides one", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(stockApi, "getStockSummary").mockResolvedValue({
      ...makeSummary(),
      quantity_source: "stock_manager_report",
      quantity_freshness: { report_date: "2026-11-09", ingested_at: null, age_hours: 32.1, status: "amber", label: "Stock report: 2026-11-09" },
    });
    renderWithQueryClient(<StockPage />);
    expect(await screen.findByText("Stock report: 2026-11-09")).toBeInTheDocument();
  });

  it("falls back to the legacy source caption when no freshness info is present (older backend)", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(stockApi, "getStockSummary").mockResolvedValue(makeSummary());
    renderWithQueryClient(<StockPage />);
    expect(await screen.findByText(/as fresh as the last export/i)).toBeInTheDocument();
  });
});

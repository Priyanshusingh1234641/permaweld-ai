import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { PnlContent } from "@/app/(dashboard)/pnl/page";
import * as accountsApi from "@/lib/api/accounts";
import type { PlData } from "@/types/accounts";

// MASTER TASK v3, Item 7 (2026-11-10) — the /pnl page always shows net
// profit (per "Keep P&L 'Provisional' now"), but must label it
// Provisional or Final depending on reference/pnl_confirmation.json's
// per-period status — same isolation pattern as
// purchase-history-page.test.tsx (the page's own content component,
// imported directly; RequireRole is a separate, already-tested concern).

function basePl(overrides: Partial<PlData>): PlData {
  return {
    total_revenue: 1000, billing_revenue: 1000, sales_revenue: 1000, total_collected: 1000,
    total_outstanding: 0, cogs: 500, gross_profit: 500, gp_margin: 50,
    salaries_est: 0, rent_est: 0, admin_est: 0, travel_expenses: 0, total_opex: 0,
    ebitda: 500, ebitda_margin: 50, tax_est: 0, net_profit: 500, np_margin: 50,
    monthly_revenue: {}, total_invoices: 0, emp_count: 0, rev_per_emp: 0, collection_pct: 0,
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("PnlContent — provisional/confirmed badge (Item 7)", () => {
  it("shows a Provisional badge when status is PROVISIONAL", async () => {
    vi.spyOn(accountsApi, "getPl").mockResolvedValue(basePl({ status: "PROVISIONAL", period: "2026-27", pnl_confirmation: null }));
    renderWithQueryClient(<PnlContent />);
    expect(await screen.findByText("Provisional")).toBeInTheDocument();
    expect(screen.queryByText(/accountant confirmed/i)).not.toBeInTheDocument();
  });

  it("shows a Final/accountant-confirmed badge when status is ACCOUNTANT_CONFIRMED", async () => {
    vi.spyOn(accountsApi, "getPl").mockResolvedValue(
      basePl({ status: "ACCOUNTANT_CONFIRMED", period: "2025-26", pnl_confirmation: { period: "2025-26", pnl_status: "accountant_confirmed", confirmed_by: "CA Sharma", confirmed_on: "2026-11-10" } })
    );
    renderWithQueryClient(<PnlContent />);
    expect(await screen.findByText(/final.*accountant confirmed/i)).toBeInTheDocument();
    expect(screen.queryByText("Provisional")).not.toBeInTheDocument();
  });

  it("net profit itself is never hidden on this page regardless of confirmation status", async () => {
    vi.spyOn(accountsApi, "getPl").mockResolvedValue(basePl({ status: "PROVISIONAL", period: "2026-27", pnl_confirmation: null, net_profit: 25462137.72 }));
    renderWithQueryClient(<PnlContent />);
    expect(await screen.findByText("Provisional")).toBeInTheDocument();
    // HeadlineMetric + the secondary grid both render net_profit — at
    // least one real rendering of the figure must be present.
    expect(screen.getAllByText("₹2.55Cr").length).toBeGreaterThan(0);
  });
});

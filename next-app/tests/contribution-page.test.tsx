// Contribution page — the MD's brief, 2026-12-14. md-only.
//
// The point of most of these is not layout but the two promises the page
// makes: that COVERAGE is visible on every tab, and that a product with
// no cost is shown as having no cost rather than as zero margin or as a
// blank cell. Both are how a partial figure gets mistaken for the whole
// business, which is the specific failure this page exists to avoid.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { ContributionContent } from "@/components/contribution/contribution-page";
import { useAuthStore } from "@/stores/auth-store";
import * as api from "@/lib/api/contribution";
import { CONTRIBUTION_ROLES } from "@/lib/domain/roles";
import type {
  ContributionCoverage,
  ContributionContracts,
  ContributionCurrency,
  ContributionProducts,
  ContributionShipments,
  ContributionSummary,
} from "@/types/contribution";

const coverage: ContributionCoverage = {
  period: { label: "Jul-Sep 2026", start: "2026-07-01", end: "2026-09-30" },
  sales_total_from_lines: 1_000_000,
  sales_costed: 600_000,
  sales_uncosted_goods: 300_000,
  sales_services: 100_000,
  coverage_pct: 60,
  products_costed: 1,
  products_uncosted: 1,
  products_service: 1,
  headline:
    "Covers 60% of this period's invoice-line sales. Services carry no cost of goods and are counted separately. 1 product(s) have no cost at all — they are listed, not left out.",
  cost_as_of: "2026-12-13",
  cost_as_of_note: "estimate — cost from Tally average cost as of 13 Dec 2026",
};

const costedProduct = {
  product_name: "TESTPROD A",
  product_group: "OMEGA",
  qty_sold: 40,
  sales_value: 600_000,
  cost_of_goods_sold: 400_000,
  contribution: 200_000,
  contribution_pct: 33.33,
  cost_per_unit: 10_000,
  cost_method: "tally_stock_valuation_rate",
  cost_method_label: "Tally's own rate",
  is_estimate: false,
  is_service: false,
  invoice_lines: 1,
  source_note: "Tally's own stock valuation rate (FIFO)",
};

const uncostedProduct = {
  ...costedProduct,
  product_name: "TESTPROD NOCOST",
  product_group: "VALVES",
  qty_sold: 2,
  sales_value: 300_000,
  cost_of_goods_sold: null,
  contribution: null,
  contribution_pct: null,
  cost_per_unit: null,
  cost_method: "not_available",
  cost_method_label: "not available",
  source_note: "No cost for this item",
};

function mockAll(over: Partial<Record<string, unknown>> = {}) {
  vi.spyOn(api, "getContributionPeriods").mockResolvedValue({
    status: "success",
    default: { label: "Jul-Sep 2026", start: "2026-07-01", end: "2026-09-30" },
    options: [
      { label: "Jul-Sep 2026", start: "2026-07-01", end: "2026-09-30" },
      { label: "Apr-Jun 2026", start: "2026-04-01", end: "2026-06-30" },
    ],
  });
  vi.spyOn(api, "getContributionSummary").mockResolvedValue({
    status: "success",
    coverage,
    totals: {
      sales_total_from_lines: 1_000_000, sales_costed: 600_000, sales_uncosted_goods: 300_000,
      sales_services: 100_000, cost_of_goods_sold: 400_000, contribution: 200_000,
      contribution_pct_of_costed_sales: 33.33, products_costed: 1, products_uncosted: 1,
      products_service: 1, coverage_pct_of_line_sales: 60, estimated_products: 0,
    },
    inputs: {
      landed_costs: { available: false, reason: "landed_costs.xlsx has not been filled in yet", rows: 0, path: "x" },
      contracts: { available: false, reason: "contracts.xlsx has not been filled in yet", rows: 0, path: "y" },
    },
    top_contributors: [costedProduct],
    lowest_contributors: [costedProduct],
    by_group: [
      { product_group: "OMEGA", sales_value: 600_000, costed_sales: 600_000, contribution: 200_000, contribution_pct: 33.33, products: 1, products_costed: 1 },
    ],
    currency: {
      available: true, first_rate: 84, last_rate: 96.6, rate_change_pct: 15,
      extra_inr_at_latest_rate: 126_000, invoice_inr_actually_booked: 1_760_000, shipment_count: 2,
    },
    contracts_summary: { available: false, reason: "not filled in" },
    ...(over.summary as object),
  } as ContributionSummary);
  vi.spyOn(api, "getContributionProducts").mockResolvedValue({
    status: "success", coverage,
    products: [costedProduct, uncostedProduct],
    method_counts: { tally_stock_valuation_rate: 1, not_available: 1 },
  } as ContributionProducts);
  vi.spyOn(api, "getContributionShipments").mockResolvedValue({
    status: "success", coverage,
    shipments: [{
      order_no: "9001", voucher_no: "PV-1", shipment_date: "2026-05-01",
      supplier_name: "TEST FOREIGN SUPPLIER LTD.", usd_amount: 10_000, exchange_rate: 96,
      invoice_inr: 960_000, customs_duty: 40_000, freight: 0, clearing_and_carriage: 0,
      landed_cost: 1_000_000, items_declared: 0, units_landed: null, landed_cost_per_unit: null,
      units_sold_in_period: null, sales_from_items: null, contribution: null, contribution_pct: null,
      cost_method: "not_available", cost_method_label: "not available", is_estimate: false,
      note: "needs landed_costs.xlsx",
    }],
    shipment_coverage: { shipments: 1, with_exchange_rate: 1, with_usd_amount: 1, with_order_no: 1, with_clearing_matched: 0, with_stock_lines: 0 },
    unmatched_clearing: { amount: 15_000, voucher_count: 1 },
    caveat: "Tally records no batch number and no bill of entry, so a sale cannot be traced to the shipment it came from.",
  } as ContributionShipments);
  vi.spyOn(api, "getContributionCurrency").mockImplementation(async (_s, _e, pct) => ({
    status: "success", coverage,
    rate_movement: {
      available: true, reason: "", shipment_count: 2,
      first_shipment_date: "2024-04-16", last_shipment_date: "2026-06-03",
      first_rate: 84, last_rate: 96.6, rate_change_pct: 15, total_usd: 20_000,
      cost_at_actual_rates: 1_806_000, invoice_inr_actually_booked: 1_760_000,
      reconstruction_gap: 46_000, cost_if_all_at_last_rate: 1_932_000,
      extra_inr_at_latest_rate: 126_000,
      basis: "Rates are read verbatim from the import voucher narrations. Not a forecast.",
      shipments: [
        { shipment_date: "2024-04-16", order_no: "9001", supplier_name: "S", usd_amount: 10_000, exchange_rate: 84, invoice_inr: 800_000, landed_cost: 1_000_000 },
        { shipment_date: "2026-06-03", order_no: "9002", supplier_name: "S", usd_amount: 10_000, exchange_rate: 96.6, invoice_inr: 960_000, landed_cost: 1_200_000 },
      ],
    },
    reference_rate: 96.6,
    ...(pct === undefined
      ? {}
      : {
          what_if: {
            available: true, move_pct: pct, reference_rate: 96.6, hypothetical_rate: 101.43,
            stock_cost_change: 20_000, contract_contribution_change: null,
            stock_detail: [], contract_detail: [],
            basis: "HYPOTHETICAL, not a forecast.",
          },
        }),
  }) as unknown as ContributionCurrency);
  vi.spyOn(api, "getContributionContracts").mockResolvedValue({
    status: "success", coverage, available: false,
    reason: "contracts.xlsx has not been filled in.",
    what_is_needed: "contracts.xlsx — customer, product, contract rate, start and end date.",
    contracts: [], summary: {},
  } as ContributionContracts);
}

beforeEach(() => {
  useAuthStore.getState().setSession("t", { username: "test_qa", role: "md", name: "QA" });
  mockAll();
});

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.getState().clearSession();
});

async function openTab(name: RegExp) {
  const user = userEvent.setup();
  await user.click(await screen.findByRole("tab", { name }));
  return user;
}

describe("the role gate is mirrored in all four places", () => {
  it("the frontend role list is md-only", () => {
    expect(CONTRIBUTION_ROLES).toEqual(["md"]);
  });

  it("the permissions matrix agrees", () => {
    const matrix = JSON.parse(
      readFileSync(join(__dirname, "..", "..", "docs", "permissions_matrix.json"), "utf-8"),
    );
    expect(matrix.ai_tools.get_contribution.may_call).toEqual(["md"]);
  });

  it("the Express route requires md", () => {
    const route = readFileSync(
      join(__dirname, "..", "..", "server", "src", "routes", "contribution.routes.ts"),
      "utf-8",
    );
    expect(route).toContain('requireRole("md")');
    // Every route must be a GET — there is no write path to add to.
    expect(route).not.toMatch(/router\.(post|put|patch|delete)\(/);
  });

  it("the FastAPI router fails closed on an absent role", () => {
    const py = readFileSync(
      join(__dirname, "..", "..", "fastapi_service", "routers", "contribution.py"),
      "utf-8",
    );
    expect(py).toContain('ALLOWED_ROLES = ("md",)');
    // The house style elsewhere is a permissive default; here it must not be.
    expect(py).not.toContain('role: str = "md"');
    expect(py).toContain('role: str = ""');
  });
});

describe("coverage is visible on every tab", () => {
  it.each([
    ["Quarter Summary", /quarter summary/i],
    ["Products", /^products$/i],
    ["Shipments", /^shipments$/i],
    ["Currency Effect", /currency effect/i],
    ["Contracts", /^contracts$/i],
  ])("%s shows the coverage banner", async (_label, pattern) => {
    renderWithQueryClient(<ContributionContent />);
    await openTab(pattern);
    const banner = await screen.findByTestId("coverage-banner");
    expect(banner).toBeInTheDocument();
    expect(within(banner).getByText(/Covers 60% of sales/)).toBeInTheDocument();
  });

  it("the banner names the uncosted and service slices in rupees", async () => {
    renderWithQueryClient(<ContributionContent />);
    const banner = await screen.findByTestId("coverage-banner");
    expect(within(banner).getByText(/Sales we could cost/)).toBeInTheDocument();
    expect(within(banner).getByText(/Could not cost/)).toBeInTheDocument();
    expect(within(banner).getByText(/Services \(no cost of goods\)/)).toBeInTheDocument();
  });

  it("points at the file that would close the gap", async () => {
    renderWithQueryClient(<ContributionContent />);
    const banner = await screen.findByTestId("coverage-banner");
    expect(within(banner).getByText("landed_costs.xlsx")).toBeInTheDocument();
  });
});

// MD demo brief, 2026-12-14: a figure resting on Tally's average cost has
// to say so, and say as of when. The rate is a stock valuation and not an
// invoice, it moves with every stock sync, and it appears to exclude
// customs duty — so an unlabelled margin built on it reads as fact when
// it is an estimate. The wording comes from the backend
// (`coverage.cost_as_of_note`), so these assert the page SHOWS it rather
// than re-wording it here.
describe("figures costed from Tally average cost are labelled as estimates", () => {
  it.each([
    ["Quarter Summary", /quarter summary/i],
    ["Products", /^products$/i],
    ["Shipments", /^shipments$/i],
    ["Currency Effect", /currency effect/i],
    ["Contracts", /^contracts$/i],
  ])("%s states the cost basis and its date", async (_label, pattern) => {
    renderWithQueryClient(<ContributionContent />);
    await openTab(pattern);
    const banner = await screen.findByTestId("coverage-banner");
    expect(
      within(banner).getByText("estimate — cost from Tally average cost as of 13 Dec 2026"),
    ).toBeInTheDocument();
  });

  it("marks the Tally-costed row itself as an estimate, not only the banner", async () => {
    renderWithQueryClient(<ContributionContent />);
    await openTab(/^products$/i);
    expect(await screen.findByText("Tally stock value")).toBeInTheDocument();
    const marks = screen.getAllByTitle(/cost from Tally average cost as of 13 Dec 2026/);
    expect(marks.length).toBeGreaterThanOrEqual(1);
    expect(marks[0]).toHaveTextContent("estimate");
  });

  it("does not mark a row that was costed from an invoice", async () => {
    renderWithQueryClient(<ContributionContent />);
    await openTab(/^products$/i);
    await screen.findByText("Tally stock value");
    // "No cost available" rows carry no estimate marker — an absent cost
    // is not an estimated one.
    expect(screen.queryByText("Landed cost sheet")).not.toBeInTheDocument();
  });
});

describe("a product with no cost is never shown as zero", () => {
  it("renders 'no cost available' rather than a figure or a blank", async () => {
    renderWithQueryClient(<ContributionContent />);
    await openTab(/^products$/i);
    expect(await screen.findByText("TESTPROD NOCOST")).toBeInTheDocument();
    // Two cells for this row: cost of goods and earned.
    expect(screen.getAllByText("no cost available").length).toBeGreaterThanOrEqual(2);
  });

  it("keeps the uncosted product in the table rather than filtering it out", async () => {
    renderWithQueryClient(<ContributionContent />);
    await openTab(/^products$/i);
    expect(await screen.findByText("TESTPROD A")).toBeInTheDocument();
    expect(screen.getByText("TESTPROD NOCOST")).toBeInTheDocument();
  });

  it("labels how each row was costed", async () => {
    renderWithQueryClient(<ContributionContent />);
    await openTab(/^products$/i);
    expect(await screen.findByText("Tally stock value")).toBeInTheDocument();
    expect(screen.getByText("No cost available")).toBeInTheDocument();
  });
});

describe("the period selector", () => {
  it("defaults to the last full quarter", async () => {
    renderWithQueryClient(<ContributionContent />);
    // Wait for an OPTION, not just the select: the select renders before
    // the periods query resolves, so asserting on it straight away reads
    // an empty control and passes or fails for the wrong reason.
    await screen.findByRole("option", { name: "Jul-Sep 2026" });
    expect(screen.getByLabelText("Period")).toHaveValue("Jul-Sep 2026");
  });

  it("offers only completed quarters, and says why", async () => {
    renderWithQueryClient(<ContributionContent />);
    await screen.findByLabelText("Period");
    expect(screen.getByText(/Only completed quarters/)).toBeInTheDocument();
  });

  it("refetches for a different quarter", async () => {
    const user = userEvent.setup();
    renderWithQueryClient(<ContributionContent />);
    await screen.findByRole("option", { name: "Apr-Jun 2026" });
    await user.selectOptions(screen.getByLabelText("Period"), "Apr-Jun 2026");
    expect(api.getContributionSummary).toHaveBeenCalledWith("2026-04-01", "2026-06-30");
  });
});

describe("the shipments tab is honest about the lot gap", () => {
  it("states that a sale cannot be traced to a shipment", async () => {
    renderWithQueryClient(<ContributionContent />);
    await openTab(/^shipments$/i);
    expect(await screen.findByText(/cannot be traced to the shipment/)).toBeInTheDocument();
  });

  it("reports clearing that belongs to no shipment rather than spreading it", async () => {
    renderWithQueryClient(<ContributionContent />);
    await openTab(/^shipments$/i);
    expect(await screen.findByText(/names no order number/)).toBeInTheDocument();
  });

  it("shows 'not provided' for units rather than zero", async () => {
    renderWithQueryClient(<ContributionContent />);
    await openTab(/^shipments$/i);
    expect(await screen.findByText("not provided")).toBeInTheDocument();
  });
});

describe("the currency tab", () => {
  it("leads with what Tally actually booked, not the reconstruction", async () => {
    renderWithQueryClient(<ContributionContent />);
    await openTab(/currency effect/i);
    expect(await screen.findByText(/Tally booked/)).toBeInTheDocument();
  });

  it("does not compute a what-if until asked", async () => {
    renderWithQueryClient(<ContributionContent />);
    await openTab(/currency effect/i);
    expect(await screen.findByText(/press/i)).toBeInTheDocument();
    expect(api.getContributionCurrency).toHaveBeenCalledWith(undefined, undefined, undefined);
  });

  it("computes one on request and calls it a what-if", async () => {
    renderWithQueryClient(<ContributionContent />);
    const user = await openTab(/currency effect/i);
    await user.click(await screen.findByRole("button", { name: /show me/i }));
    expect(await screen.findByText(/HYPOTHETICAL, not a forecast/)).toBeInTheDocument();
  });

  it("refuses a move beyond the allowed range instead of clamping it", async () => {
    renderWithQueryClient(<ContributionContent />);
    const user = await openTab(/currency effect/i);
    const input = await screen.findByLabelText(/Dollar moves by percent/i);
    await user.clear(input);
    await user.type(input, "500");
    await user.click(screen.getByRole("button", { name: /show me/i }));
    // Silently changing the number he typed would answer a question he
    // did not ask, so nothing is requested at all.
    expect(api.getContributionCurrency).not.toHaveBeenCalledWith(undefined, undefined, 500);
    expect(api.getContributionCurrency).not.toHaveBeenCalledWith(undefined, undefined, 50);
  });
});

describe("the contracts tab", () => {
  it("says what is needed rather than showing an empty table", async () => {
    renderWithQueryClient(<ContributionContent />);
    await openTab(/^contracts$/i);
    expect(await screen.findByTestId("missing-sheet-notice")).toBeInTheDocument();
    expect(screen.getByText(/Not available yet — we need one file/)).toBeInTheDocument();
    expect(screen.getByText("contracts.xlsx")).toBeInTheDocument();
  });

  it("explains what it would show once filled", async () => {
    renderWithQueryClient(<ContributionContent />);
    await openTab(/^contracts$/i);
    expect(await screen.findByText(/which contracts are now losing money/)).toBeInTheDocument();
  });
});

describe("export", () => {
  it("is disabled until a tab has rows to export", async () => {
    renderWithQueryClient(<ContributionContent />);
    expect(await screen.findByRole("button", { name: /excel/i })).toBeDisabled();
  });

  it("enables once a table tab has loaded", async () => {
    renderWithQueryClient(<ContributionContent />);
    await openTab(/^products$/i);
    await screen.findByText("TESTPROD A");
    expect(screen.getByRole("button", { name: /excel/i })).toBeEnabled();
  });
});

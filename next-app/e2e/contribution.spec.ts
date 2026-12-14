// Contribution page — the MD's brief, 2026-12-14. Screenshots for the demo.
//
// WHICH APP THIS RUNS AGAINST. Not the live one. Staff are online, so no
// restart is allowed, and rebuilding the live `.next/` underneath the
// running server would break the app for them even without one. This runs
// against a SECOND instance built into its own directory on another port,
// exactly as the project CLAUDE.md's live-test rule prescribes:
//
//   cd next-app
//   NEXT_DIST_DIR=.next-e2e npm run build
//   NEXT_DIST_DIR=.next-e2e npx next start -p 3100
//   PERMABOT_E2E_BASE_URL=http://localhost:3100 npx playwright test e2e/contribution.spec.ts
//
// Undo afterwards: that build rewrites next-app/tsconfig.json (adding
// `.next-e2e/types` includes). `git checkout -- next-app/tsconfig.json`
// after the run and never commit it.
//
// WHAT IS STUBBED, AND WHAT THAT DOES AND DOES NOT PROVE. POST
// /api/auth/refresh (no credential is available, and CLAUDE.md forbids
// printing a plaintext test password) and the six GET
// /api/contribution/* responses (determinism, and so this committed file
// carries no real supplier name or rupee figure — CLAUDE.md's rule on
// where real figures may live). So this tests the RENDERING contract and
// not the browser -> Express -> FastAPI transport. The backend half is
// covered hermetically by tests/test_contribution_engine.py and was
// exercised against the real store via the FastAPI TestClient.
//
// The stubbed payloads are the real SHAPES the endpoints return; the
// figures are rounded stand-ins.
import { expect, test, type Page, type Route } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";

// private_docs/ is gitignored. These screenshots are of synthetic data,
// but they live beside the real-data ones and the demo pack points here,
// so they go to the same place.
const SCREENSHOT_DIR = resolve(__dirname, "../../private_docs/screenshots/contribution");

const COVERAGE = {
  period: { label: "Jul-Sep 2026", start: "2026-07-01", end: "2026-09-30" },
  sales_total_from_lines: 25_000_000,
  sales_costed: 16_500_000,
  sales_uncosted_goods: 2_500_000,
  sales_services: 6_000_000,
  coverage_pct: 66,
  products_costed: 38,
  products_uncosted: 5,
  products_service: 13,
  headline:
    "Covers 66% of this period's invoice-line sales. Services carry no cost of goods and are counted separately. 5 product(s) have no cost at all — they are listed, not left out.",
  // MD demo brief, 2026-12-14. Every costed figure on this page rests on
  // Tally's average cost (the live store has 38 of 38 costed products on
  // `tally_stock_valuation_rate` and none on the landed-cost sheet), so
  // the label is not a corner case — it belongs on every figure shown.
  cost_as_of: "2026-12-13",
  cost_as_of_note: "estimate — cost from Tally average cost as of 13 Dec 2026",
};

function product(over: Record<string, unknown> = {}) {
  return {
    product_name: "DEMO ALLOY 85 5KG",
    product_group: "OMEGA",
    qty_sold: 490,
    sales_value: 2_950_000,
    cost_of_goods_sold: 1_800_000,
    contribution: 1_150_000,
    contribution_pct: 38.9,
    cost_per_unit: 3_685,
    cost_method: "tally_stock_valuation_rate",
    cost_method_label: "Tally's own stock valuation rate (FIFO)",
    is_estimate: false,
    is_service: false,
    invoice_lines: 6,
    source_note: "Tally's own stock valuation rate (FIFO); closing balance 315.00 KGS.",
    ...over,
  };
}

const PRODUCTS = [
  product(),
  product({ product_name: "DEMO ALLOY 77 5KG", sales_value: 3_040_000, contribution: 1_050_000, contribution_pct: 34.6 }),
  product({ product_name: "DEMO FLUX 303 12G", product_group: "MAGNA", sales_value: 870_000, contribution: 383_000, contribution_pct: 44.0 }),
  product({
    product_name: "DEMO BALL VALVE DN65",
    product_group: "VALVES",
    qty_sold: 1,
    sales_value: 2_140_000,
    cost_of_goods_sold: null,
    contribution: null,
    contribution_pct: null,
    cost_per_unit: null,
    cost_method: "not_available",
    cost_method_label: "Not available",
    source_note: "No cost for this item: it has never appeared on a purchase line and the landed-cost sheet does not cover it.",
  }),
  product({
    product_name: "Demo Survey Service",
    product_group: "Services",
    qty_sold: 3,
    sales_value: 1_820_000,
    cost_of_goods_sold: null,
    contribution: null,
    contribution_pct: null,
    cost_per_unit: null,
    cost_method: "service_no_cogs",
    cost_method_label: "A service has no cost of goods",
    is_service: true,
    source_note: "A service has no cost of goods.",
  }),
];

const SHIPMENTS = [
  {
    order_no: "2004", voucher_no: "DEMO-PV-2004", shipment_date: "2025-06-26",
    supplier_name: "DEMO OVERSEAS SUPPLIER LTD.", usd_amount: 42_916, exchange_rate: 86.75,
    invoice_inr: 3_706_000, customs_duty: 1_080_000, freight: 0, clearing_and_carriage: 113_000,
    landed_cost: 4_899_000, items_declared: 0, units_landed: null, landed_cost_per_unit: null,
    units_sold_in_period: null, sales_from_items: null, contribution: null, contribution_pct: null,
    cost_method: "not_available", cost_method_label: "Not available", is_estimate: false,
    note: "Landed cost, duty and the exchange rate are from Tally. Units and contribution need this shipment's rows in landed_costs.xlsx.",
  },
  {
    order_no: "3003", voucher_no: "DEMO-PV-3003", shipment_date: "2026-06-03",
    supplier_name: "DEMO OVERSEAS SUPPLIER LTD.", usd_amount: 40_130, exchange_rate: 97.05,
    invoice_inr: 3_629_000, customs_duty: 1_138_000, freight: 0, clearing_and_carriage: 0,
    landed_cost: 4_767_000, items_declared: 0, units_landed: null, landed_cost_per_unit: null,
    units_sold_in_period: null, sales_from_items: null, contribution: null, contribution_pct: null,
    cost_method: "not_available", cost_method_label: "Not available", is_estimate: false,
    note: "Landed cost, duty and the exchange rate are from Tally.",
  },
];

const RATE_SHIPMENTS = [
  ["2024-04-16", 84.35], ["2024-07-24", 84.45], ["2024-08-28", 84.85], ["2024-10-08", 84.6],
  ["2024-11-15", 84.95], ["2024-12-31", 85.95], ["2025-04-16", 86.6], ["2025-05-15", 85.55],
  ["2025-06-26", 86.75], ["2025-08-31", 86.8], ["2026-06-03", 97.05], ["2026-07-28", 97.2],
].map(([date, rate]) => ({
  shipment_date: date as string, order_no: null, supplier_name: "DEMO OVERSEAS SUPPLIER LTD.",
  usd_amount: 30_000, exchange_rate: rate as number, invoice_inr: 2_600_000, landed_cost: 3_400_000,
}));

async function stub(page: Page) {
  await page.route("**/api/auth/refresh", (route: Route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      // `accessToken`, NOT `token`: client.ts's refreshAccessToken reads
      // data.accessToken and passes it to setSession. With the wrong key
      // the session is set to undefined, AuthGuard sees no user and the
      // app renders the login screen — which is exactly what the first
      // run of this spec captured.
      body: JSON.stringify({
        accessToken: "e2e-stub-token",
        user: { username: "e2e_md", role: "md", name: "E2E Reviewer" },
      }),
    }),
  );

  const json = (body: unknown) => (route: Route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });

  await page.route("**/api/contribution/periods", json({
    status: "success",
    default: COVERAGE.period,
    options: [
      COVERAGE.period,
      { label: "Apr-Jun 2026", start: "2026-04-01", end: "2026-06-30" },
      { label: "Jan-Mar 2026", start: "2026-01-01", end: "2026-03-31" },
    ],
  }));

  await page.route("**/api/contribution/summary*", json({
    status: "success",
    coverage: COVERAGE,
    totals: {
      sales_total_from_lines: 25_000_000, sales_costed: 16_500_000, sales_uncosted_goods: 2_500_000,
      sales_services: 6_000_000, cost_of_goods_sold: 10_800_000, contribution: 6_000_000,
      contribution_pct_of_costed_sales: 35.8, products_costed: 38, products_uncosted: 5,
      products_service: 13, coverage_pct_of_line_sales: 66, estimated_products: 0,
    },
    inputs: {
      landed_costs: { available: false, reason: "landed_costs.xlsx exists but has no completed rows (20 partly-filled row(s) skipped)", rows: 0, path: "" },
      contracts: { available: false, reason: "contracts.xlsx has not been filled in yet", rows: 0, path: "" },
    },
    top_contributors: PRODUCTS.slice(0, 3),
    lowest_contributors: [PRODUCTS[2], PRODUCTS[0]],
    by_group: [
      { product_group: "OMEGA", sales_value: 11_000_000, costed_sales: 11_000_000, contribution: 4_100_000, contribution_pct: 37.4, products: 14, products_costed: 14 },
      { product_group: "VALVES", sales_value: 4_700_000, costed_sales: 2_600_000, contribution: 580_000, contribution_pct: 22.3, products: 9, products_costed: 7 },
      { product_group: "MAGNA", sales_value: 2_570_000, costed_sales: 2_570_000, contribution: 1_070_000, contribution_pct: 41.6, products: 8, products_costed: 8 },
      { product_group: "TLV Traps", sales_value: 588_000, costed_sales: 330_000, contribution: 72_000, contribution_pct: 21.8, products: 5, products_costed: 4 },
    ],
    currency: {
      available: true, first_rate: 84.35, last_rate: 97.2, rate_change_pct: 15.23,
      extra_inr_at_latest_rate: 5_600_000, invoice_inr_actually_booked: 42_000_000, shipment_count: 18,
    },
    contracts_summary: { available: false, reason: "contracts.xlsx has not been filled in." },
  }));

  await page.route("**/api/contribution/products*", json({
    status: "success", coverage: COVERAGE, products: PRODUCTS,
    method_counts: { tally_stock_valuation_rate: 38, not_available: 5, service_no_cogs: 13 },
  }));

  await page.route("**/api/contribution/shipments*", json({
    status: "success", coverage: COVERAGE, shipments: SHIPMENTS,
    shipment_coverage: { shipments: 20, with_exchange_rate: 18, with_usd_amount: 20, with_order_no: 19, with_clearing_matched: 17, with_stock_lines: 0 },
    unmatched_clearing: { amount: 1_095_000, voucher_count: 44 },
    caveat: "Tally records no batch number and no bill of entry, so a sale cannot be traced to the shipment it came from. Sales shown against a shipment are this period's sales of the items that shipment brought.",
  }));

  await page.route("**/api/contribution/currency*", (route: Route) => {
    const hasWhatIf = route.request().url().includes("what_if_pct");
    return json({
      status: "success", coverage: COVERAGE,
      rate_movement: {
        available: true, reason: "", shipment_count: 18,
        first_shipment_date: "2024-04-16", last_shipment_date: "2026-07-28",
        first_rate: 84.35, last_rate: 97.2, rate_change: 12.85, rate_change_pct: 15.23,
        total_usd: 523_249, cost_at_actual_rates: 45_200_000,
        invoice_inr_actually_booked: 42_000_000, reconstruction_gap: 3_200_000,
        cost_if_all_at_first_rate: 44_100_000, cost_if_all_at_last_rate: 50_800_000,
        extra_inr_at_latest_rate: 5_600_000,
        basis: "Rates are read verbatim from the import voucher narrations. The 'if all at' figures reprice the SAME dollars at one rate — a restatement of what happened, not a forecast.",
        shipments: RATE_SHIPMENTS,
      },
      reference_rate: 97.2,
      ...(hasWhatIf
        ? {
            what_if: {
              available: true, move_pct: 5, reference_rate: 97.2, hypothetical_rate: 102.06,
              stock_cost_change: 540_000, contract_contribution_change: null,
              stock_detail: [], contract_detail: [],
              basis: "HYPOTHETICAL, not a forecast. Applies a +5.0% move to 97.2, the latest rate written on our own import vouchers.",
            },
          }
        : {}),
    })(route);
  });

  await page.route("**/api/contribution/contracts*", json({
    status: "success", coverage: COVERAGE, available: false,
    reason: "contracts.xlsx has not been filled in. No contract rate exists in Tally, in the quotation log or in the awarded-tender records — it was checked.",
    what_is_needed: "contracts.xlsx — customer, product, contract rate, start and end date, and whether a price increase may be passed on.",
    contracts: [], summary: {},
  }));
}

test.beforeAll(() => {
  mkdirSync(SCREENSHOT_DIR, { recursive: true });
});

test.beforeEach(async ({ page }) => {
  await stub(page);
});

async function openContribution(page: Page) {
  await page.goto("/contribution");
  // The coverage banner is the one element that must be on every tab, so
  // it doubles as the page's readiness signal.
  await expect(page.getByTestId("coverage-banner").first()).toBeVisible({ timeout: 20_000 });
}

test("quarter summary, with coverage stated", async ({ page }) => {
  await openContribution(page);
  await expect(page.getByText(/Covers 66% of sales/).first()).toBeVisible();
  await expect(page.getByText("What we earned")).toBeVisible();
  // recharts animates; let the bars settle before capturing, or the
  // screenshot shows a half-drawn chart that reads as a bug.
  await page.waitForTimeout(1_800);
  await page.screenshot({ path: `${SCREENSHOT_DIR}/01-quarter-summary.png`, fullPage: true });
});

test("every figure says it rests on Tally average cost, and as of when", async ({ page }) => {
  // The demo's whole claim is that these margins are labelled honestly.
  // 38 of 38 costed products in the live store come from Tally's average
  // cost, so an unlabelled figure here would be an unlabelled estimate
  // on every single line.
  await openContribution(page);
  const note = "estimate — cost from Tally average cost as of 13 Dec 2026";
  await expect(page.getByText(note).first()).toBeVisible();

  // On every tab, not just the one that happens to load first.
  for (const tab of ["Products", "Shipments", "Currency Effect", "Contracts"]) {
    await page.getByRole("tab", { name: new RegExp(`^${tab}$`) }).click();
    await expect(page.getByText(note).first()).toBeVisible();
  }

  // And on the row itself, not only in the banner.
  await page.getByRole("tab", { name: /^Products$/ }).click();
  await expect(page.getByTitle(/cost from Tally average cost as of 13 Dec 2026/).first()).toBeVisible();
  await page.screenshot({ path: `${SCREENSHOT_DIR}/07-estimate-labelling.png`, fullPage: true });
});

test("products, including one with no cost at all", async ({ page }) => {
  await openContribution(page);
  await page.getByRole("tab", { name: /^Products$/ }).click();
  await expect(page.getByText("DEMO BALL VALVE DN65")).toBeVisible();
  // The point of the tab: an uncosted product is shown as uncosted.
  await expect(page.getByText("no cost available").first()).toBeVisible();
  await expect(page.getByText("No cost available").first()).toBeVisible();
  await page.screenshot({ path: `${SCREENSHOT_DIR}/02-products.png`, fullPage: true });
});

test("shipments, with the lot-tracing caveat visible", async ({ page }) => {
  await openContribution(page);
  await page.getByRole("tab", { name: /^Shipments$/ }).click();
  await expect(page.getByText(/cannot be traced to the shipment/)).toBeVisible();
  await expect(page.getByText(/names no order number/)).toBeVisible();
  await page.screenshot({ path: `${SCREENSHOT_DIR}/03-shipments.png`, fullPage: true });
});

test("currency effect, with the recorded rate series", async ({ page }) => {
  await openContribution(page);
  await page.getByRole("tab", { name: /Currency Effect/ }).click();
  await expect(page.getByText("Rate now")).toBeVisible();
  await expect(page.getByText(/Tally booked/)).toBeVisible();
  await page.waitForTimeout(1_800);
  await page.screenshot({ path: `${SCREENSHOT_DIR}/04-currency.png`, fullPage: true });
});

test("the what-if says plainly that it is not a forecast", async ({ page }) => {
  await openContribution(page);
  await page.getByRole("tab", { name: /Currency Effect/ }).click();
  await page.getByRole("button", { name: /Show me/ }).click();
  await expect(page.getByText(/HYPOTHETICAL, not a forecast/)).toBeVisible();
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${SCREENSHOT_DIR}/05-currency-what-if.png`, fullPage: true });
});

test("contracts says what is needed rather than showing nothing", async ({ page }) => {
  await openContribution(page);
  await page.getByRole("tab", { name: /^Contracts$/ }).click();
  await expect(page.getByTestId("missing-sheet-notice")).toBeVisible();
  await expect(page.getByText(/Not available yet/)).toBeVisible();
  await page.screenshot({ path: `${SCREENSHOT_DIR}/06-contracts.png`, fullPage: true });
});

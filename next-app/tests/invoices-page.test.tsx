import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { InvoicesContent } from "@/app/(dashboard)/invoices/page";
import * as invoicesApi from "@/lib/api/invoices";
import type { InvoiceRecord } from "@/types/invoices";

// Phase 83A — the Phase 83 audit found that OPEN_INVOICE's ui_action
// rendered and validated correctly on all three gates, but
// invoices/page.tsx never read "?invoice=" at all, so clicking the card
// always landed on the unfiltered New Invoice tab. This asserts the fix at
// the page level: the tab itself must switch, not just the list filter.
// Mirrors purchase-history-page.test.tsx's own fixed-mock pattern for
// next/navigation (one param set per test file).

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("invoice=INV-1042"),
}));

/** The client name appears in a table cell AND in the filter dropdown, so
 *  row assertions are scoped to the table body. */
function bodyText(): string {
  return document.querySelector("tbody")?.textContent ?? "";
}

function mockMeta() {
  vi.spyOn(invoicesApi, "getInvoiceMeta").mockResolvedValue({
    states: ["Karnataka"], state_codes: { Karnataka: "29" }, gst_rates: [0, 5, 12, 18, 28],
    default_gst_rate: 18, payment_statuses: ["Unpaid", "Partly paid", "Paid"], today: "2026-12-03",
  });
}

function makeInvoices(): InvoiceRecord[] {
  return [{ invoice_no: "INV-1042", invoice_date: "2026-06-11", client_name: "Demo Customer 20", items: [], grand_total: 21240, gst_amount: 1240 }];
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("InvoicesContent — Phase 83A OPEN_INVOICE fix", () => {
  it("switches to the All Invoices tab and pre-filters to the exact invoice when ?invoice= is present", async () => {
    mockMeta();
    vi.spyOn(invoicesApi, "getInvoices").mockResolvedValue({ invoices: makeInvoices() });

    renderWithQueryClient(<InvoicesContent />);

    await screen.findByText("INV-1042");
    expect(bodyText()).toContain("Demo Customer 20");
    expect(screen.getByLabelText("Search sales_invoices")).toHaveValue("INV-1042");
  });
});

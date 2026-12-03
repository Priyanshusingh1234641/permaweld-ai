import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { InvoiceListTab } from "@/components/invoices/invoice-list-tab";
import * as invoicesApi from "@/lib/api/invoices";
import type { InvoiceRecord } from "@/types/invoices";

// Phase 83A — fixes the Phase 83 audit finding that OPEN_INVOICE's
// "?invoice=<invoice_no>" query param (lib/actions/action-registry.ts) was
// silently ignored by this page: the card rendered and validated correctly,
// but clicking it always landed on the unfiltered New Invoice tab instead of
// opening the requested invoice. Mirrors
// past-quotations-initial-search.test.tsx's identical pattern for
// OPEN_QUOTATION.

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
  return [
    { invoice_no: "INV-1042", invoice_date: "2026-06-11", client_name: "Demo Customer 20", items: [], grand_total: 21240, gst_amount: 1240 },
    { invoice_no: "INV-1043", invoice_date: "2026-06-12", client_name: "Demo Customer 41", items: [], grand_total: 50000, gst_amount: 5000 },
  ];
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("InvoiceListTab initialSearch (Phase 83A — OPEN_INVOICE fix)", () => {
  it("pre-filters to the exact referenced invoice when initialSearch is provided", async () => {
    mockMeta();
    vi.spyOn(invoicesApi, "getInvoices").mockResolvedValue({ invoices: makeInvoices() });
    renderWithQueryClient(<InvoiceListTab initialSearch="INV-1042" />);

    await screen.findByText("INV-1042");
    expect(bodyText()).toContain("Demo Customer 20");
    expect(bodyText()).not.toContain("Demo Customer 41");
    expect(screen.getByLabelText("Search sales_invoices")).toHaveValue("INV-1042");
  });

  it("shows every invoice (the existing, unchanged default) when initialSearch is omitted — no regression", async () => {
    mockMeta();
    vi.spyOn(invoicesApi, "getInvoices").mockResolvedValue({ invoices: makeInvoices() });
    renderWithQueryClient(<InvoiceListTab />);

    await screen.findByText("INV-1042");
    expect(bodyText()).toContain("Demo Customer 20");
    expect(bodyText()).toContain("Demo Customer 41");
  });

  it("shows an honest 'no matching invoice' state for a stale/nonexistent reference — never silently falls back to the full list", async () => {
    mockMeta();
    vi.spyOn(invoicesApi, "getInvoices").mockResolvedValue({ invoices: makeInvoices() });
    renderWithQueryClient(<InvoiceListTab initialSearch="INV-9999" />);

    await screen.findByLabelText("Search sales_invoices");
    // The honest empty state: says the filters match nothing rather than
    // silently showing every invoice as if the reference had resolved.
    expect(await screen.findByText("No records match these filters.")).toBeInTheDocument();
    expect(bodyText()).not.toContain("Demo Customer 20");
    expect(bodyText()).not.toContain("Demo Customer 41");
  });

  it("the user can still change the pre-filled search — never locked", async () => {
    mockMeta();
    vi.spyOn(invoicesApi, "getInvoices").mockResolvedValue({ invoices: makeInvoices() });
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();

    renderWithQueryClient(<InvoiceListTab initialSearch="INV-1042" />);
    await screen.findByText("INV-1042");

    const input = screen.getByLabelText("Search sales_invoices");
    await user.clear(input);
    await user.type(input, "1043");

    await waitFor(() => {
      expect(bodyText()).toContain("Demo Customer 41");
      expect(bodyText()).not.toContain("Demo Customer 20");
    });
  });
});

import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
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
    vi.spyOn(invoicesApi, "getInvoices").mockResolvedValue({ invoices: makeInvoices() });
    renderWithQueryClient(<InvoiceListTab initialSearch="INV-1042" />);

    expect(await screen.findByText(/Demo Customer 20/)).toBeInTheDocument();
    expect(screen.queryByText(/Demo Customer 41/)).not.toBeInTheDocument();
    expect(screen.getByPlaceholderText("Search invoice number…")).toHaveValue("INV-1042");
  });

  it("shows every invoice (the existing, unchanged default) when initialSearch is omitted — no regression", async () => {
    vi.spyOn(invoicesApi, "getInvoices").mockResolvedValue({ invoices: makeInvoices() });
    renderWithQueryClient(<InvoiceListTab />);

    expect(await screen.findByText(/Demo Customer 20/)).toBeInTheDocument();
    expect(screen.getByText(/Demo Customer 41/)).toBeInTheDocument();
  });

  it("shows an honest 'no matching invoice' state for a stale/nonexistent reference — never silently falls back to the full list", async () => {
    vi.spyOn(invoicesApi, "getInvoices").mockResolvedValue({ invoices: makeInvoices() });
    renderWithQueryClient(<InvoiceListTab initialSearch="INV-9999" />);

    await screen.findByPlaceholderText("Search invoice number…");
    expect(screen.getByText(/No matching invoice/)).toBeInTheDocument();
    expect(screen.queryByText(/Demo Customer 20/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Demo Customer 41/)).not.toBeInTheDocument();
  });

  it("the user can still change the pre-filled search — never locked", async () => {
    vi.spyOn(invoicesApi, "getInvoices").mockResolvedValue({ invoices: makeInvoices() });
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();

    renderWithQueryClient(<InvoiceListTab initialSearch="INV-1042" />);
    await screen.findByText(/Demo Customer 20/);

    const input = screen.getByPlaceholderText("Search invoice number…");
    await user.clear(input);
    await user.type(input, "1043");

    expect(screen.getByText(/Demo Customer 41/)).toBeInTheDocument();
    expect(screen.queryByText(/Demo Customer 20/)).not.toBeInTheDocument();
  });
});

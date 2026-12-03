import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { NewInvoiceTab } from "@/components/invoices/new-invoice-tab";
import { ApiError } from "@/lib/api/client";
import * as invoicesApi from "@/lib/api/invoices";
import * as dataEntryApi from "@/lib/api/data-entry";
import * as stockApi from "@/lib/api/stock";
import { EMPTY_DATA_ENTRY_META } from "@/types/data-entry";

// MASTER TASK v3, Part 7 — the /invoices duplicate-invoice guard's
// frontend confirm flow. A real 409 from the backend must offer an
// explicit "Confirm & Overwrite" step, never a dead-end error and never
// a silent auto-retry.
//
// Updated 2026-12-03 for the PART 4 rework: the invoice number is an
// editable input rather than read-only text, the item placeholders are
// now "Description"/"Price", and the save result carries the whole
// invoice record.

export function invoiceResult(over: Partial<invoicesApi.CreateInvoiceResult> = {}): invoicesApi.CreateInvoiceResult {
  return {
    invoice_no: "PWL/INV/2026/001",
    invoice_date: "2026-12-03",
    client_name: "Tamilnadu Newsprint",
    items: [],
    grand_total: 590,
    grand_total_in_words: "Rupees Five Hundred Ninety Only",
    // Deduction is OFF by default (urgent fix, 2026-12-03) — fixtures
    // default to that, same as the real backend.
    stock_deduction_applied: false,
    ...over,
  };
}

export function mockInvoiceDeps() {
  vi.spyOn(dataEntryApi, "getDataEntryMeta").mockResolvedValue(EMPTY_DATA_ENTRY_META);
  vi.spyOn(stockApi, "getStockProducts").mockResolvedValue({ products: [] });
  vi.spyOn(invoicesApi, "getInvoiceAwarded").mockResolvedValue({ rows: [] });
  vi.spyOn(invoicesApi, "getNextInvoiceNumber").mockResolvedValue({ invoice_no: "PWL/INV/2026/001" });
  vi.spyOn(invoicesApi, "getInvoiceMeta").mockResolvedValue({
    states: ["Karnataka", "Maharashtra", "Tamil Nadu"],
    state_codes: { Karnataka: "29", Maharashtra: "27", "Tamil Nadu": "33" },
    gst_rates: [0, 5, 12, 18, 28],
    default_gst_rate: 18,
    payment_statuses: ["Unpaid", "Partly paid", "Paid"],
    today: "2026-12-03",
  });
}

// ClientCombobox renders a bare <input> with no placeholder/aria-label (a
// pre-existing accessibility gap). Every input this rework added carries
// an aria-label, so excluding those finds the combobox reliably even
// though the Invoice No. field now renders above it.
export const CLIENT_INPUT_SELECTOR = 'input[type="text"]:not([aria-label]), input:not([type]):not([aria-label])';

export async function fillInvoice(container: HTMLElement, user: ReturnType<typeof userEvent.setup>) {
  const clientInput = container.querySelectorAll(CLIENT_INPUT_SELECTOR)[0] as HTMLInputElement;
  await user.type(clientInput, "Tamilnadu Newsprint");
  await user.type(screen.getByPlaceholderText("Description"), "Omega 77");
  const price = screen.getByPlaceholderText("Price");
  await user.clear(price);
  await user.type(price, "500");
}

describe("NewInvoiceTab — duplicate-invoice confirm flow", () => {
  beforeEach(mockInvoiceDeps);
  afterEach(() => {
    vi.restoreAllMocks();
  });

  async function fillAndSubmit(container: HTMLElement, user: ReturnType<typeof userEvent.setup>) {
    await fillInvoice(container, user);
    await user.click(screen.getByText("Save Invoice"));
  }

  it("a real 409 shows the confirm card with the backend's own message, never a dead-end error", async () => {
    vi.spyOn(invoicesApi, "createInvoice").mockRejectedValue(
      new ApiError(409, {
        detail:
          "Invoice number PWL/INV/2026/001 already exists (client 'Old Client', total 1000, saved 2026-10-01 10:00). Resubmit with confirm_duplicate=true to overwrite — stock will NOT be deducted again.",
      })
    );
    const user = userEvent.setup();
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");

    await fillAndSubmit(container, user);

    expect(await screen.findByText(/already exists/)).toBeInTheDocument();
    expect(screen.getByText(/Confirm & Overwrite/)).toBeInTheDocument();
  });

  it("confirming resubmits with confirm_duplicate: true, and the skipped-deduction note is shown on success", async () => {
    const createSpy = vi
      .spyOn(invoicesApi, "createInvoice")
      .mockRejectedValueOnce(new ApiError(409, { detail: "Invoice already exists." }))
      .mockResolvedValueOnce(
        invoiceResult({ stock_deduction_skipped: true, stock_deduction_note: "Stock was NOT deducted again." })
      );
    const user = userEvent.setup();
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");

    await fillAndSubmit(container, user);
    await screen.findByText(/Confirm & Overwrite/);
    await user.click(screen.getByText(/Confirm & Overwrite/));

    await waitFor(() => expect(createSpy.mock.calls.at(-1)?.[0]).toMatchObject({ confirm_duplicate: true }));
    expect(await screen.findByText(/Stock was NOT deducted again\./)).toBeInTheDocument();
  });

  it("a non-409 error shows a plain error, never the duplicate-confirm card", async () => {
    vi.spyOn(invoicesApi, "createInvoice").mockRejectedValue(new ApiError(500, { detail: "Failed to save invoice" }));
    const user = userEvent.setup();
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");

    await fillAndSubmit(container, user);

    expect(await screen.findByText("Failed to save invoice")).toBeInTheDocument();
    expect(screen.queryByText(/Confirm & Overwrite/)).not.toBeInTheDocument();
  });

  it("the first save attempt never sends confirm_duplicate: true", async () => {
    const createSpy = vi.spyOn(invoicesApi, "createInvoice").mockResolvedValue(invoiceResult());
    const user = userEvent.setup();
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");

    await fillAndSubmit(container, user);

    await waitFor(() => expect(createSpy.mock.calls.at(-1)?.[0]).toMatchObject({ confirm_duplicate: false }));
  });
});

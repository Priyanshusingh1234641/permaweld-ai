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

describe("NewInvoiceTab — duplicate-invoice confirm flow", () => {
  beforeEach(() => {
    vi.spyOn(dataEntryApi, "getDataEntryMeta").mockResolvedValue(EMPTY_DATA_ENTRY_META);
    vi.spyOn(stockApi, "getStockProducts").mockResolvedValue({ products: [] });
    vi.spyOn(invoicesApi, "getInvoiceAwarded").mockResolvedValue({ rows: [] });
    vi.spyOn(invoicesApi, "getNextInvoiceNumber").mockResolvedValue({ invoice_no: "PWL/INV/2026/001" });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  // ClientCombobox renders a bare <input> with no placeholder/aria-label
  // (a pre-existing, unrelated accessibility gap — not this fix's job to
  // close) — located by DOM order instead: the invoice-date input is
  // type="date" (excluded from role="textbox"), so the first plain text
  // input in the top grid is Client Name.
  async function fillAndSubmit(container: HTMLElement, user: ReturnType<typeof userEvent.setup>) {
    const clientInput = container.querySelectorAll('input[type="text"], input:not([type])')[0] as HTMLInputElement;
    await user.type(clientInput, "Tamilnadu Newsprint");
    await user.type(screen.getByPlaceholderText("Product/Description"), "Omega 77");
    await user.clear(screen.getByPlaceholderText("Rate"));
    await user.type(screen.getByPlaceholderText("Rate"), "500");
    await user.click(screen.getByText("Save Invoice"));
  }

  it("a real 409 shows the confirm card with the backend's own message, never a dead-end error", async () => {
    vi.spyOn(invoicesApi, "createInvoice").mockRejectedValue(
      new ApiError(409, { error: "Invoice 'PWL/INV/2026/001' already exists (client 'Old Client', grand_total 1000, saved 2026-10-01 10:00). Resubmit with confirm_duplicate=true to overwrite — stock will NOT be re-deducted." })
    );
    const user = userEvent.setup();
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByText("PWL/INV/2026/001");

    await fillAndSubmit(container, user);

    expect(await screen.findByText(/already exists/)).toBeInTheDocument();
    expect(screen.getByText(/Confirm & Overwrite/)).toBeInTheDocument();
  });

  it("confirming resubmits with confirm_duplicate: true, and the skipped-deduction note is shown on success", async () => {
    const createSpy = vi
      .spyOn(invoicesApi, "createInvoice")
      .mockRejectedValueOnce(new ApiError(409, { error: "Invoice already exists." }))
      .mockResolvedValueOnce({ grand_total: 590, stock_deduction_skipped: true, stock_deduction_note: "Stock was NOT re-deducted." });
    const user = userEvent.setup();
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByText("PWL/INV/2026/001");

    await fillAndSubmit(container, user);
    await screen.findByText(/Confirm & Overwrite/);
    await user.click(screen.getByText(/Confirm & Overwrite/));

    await waitFor(() => expect(createSpy.mock.calls.at(-1)?.[0]).toMatchObject({ confirm_duplicate: true }));
    expect(await screen.findByText(/Stock was NOT re-deducted\./)).toBeInTheDocument();
  });

  it("a non-409 error shows a plain error, never the duplicate-confirm card", async () => {
    vi.spyOn(invoicesApi, "createInvoice").mockRejectedValue(new ApiError(500, { error: "Failed to save invoice" }));
    const user = userEvent.setup();
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByText("PWL/INV/2026/001");

    await fillAndSubmit(container, user);

    expect(await screen.findByText("Failed to save invoice")).toBeInTheDocument();
    expect(screen.queryByText(/Confirm & Overwrite/)).not.toBeInTheDocument();
  });

  it("the first save attempt never sends confirm_duplicate: true", async () => {
    const createSpy = vi.spyOn(invoicesApi, "createInvoice").mockResolvedValue({ grand_total: 590 });
    const user = userEvent.setup();
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByText("PWL/INV/2026/001");

    await fillAndSubmit(container, user);

    await waitFor(() => expect(createSpy.mock.calls.at(-1)?.[0]).toMatchObject({ confirm_duplicate: false }));
  });
});

import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { NewQuotationTab } from "@/components/quotation/new-quotation-tab";
import * as dataEntryApi from "@/lib/api/data-entry";
import * as stockApi from "@/lib/api/stock";
import * as quotationApi from "@/lib/api/quotation";
import { EMPTY_DATA_ENTRY_META } from "@/types/data-entry";

// Regression tests for the 2026-12-02 quotation save/edit rework: two
// distinct actions (Save Quotation/Save Changes vs Generate PDF), the
// first Save on a brand-new quotation binding this session to the real
// allocated quote_no so every action after it edits that SAME entry.

function mockMeta() {
  vi.spyOn(dataEntryApi, "getDataEntryMeta").mockResolvedValue(EMPTY_DATA_ENTRY_META);
  vi.spyOn(stockApi, "getStockProducts").mockResolvedValue({ products: [] });
}

// ClientCombobox renders a bare <input> with no placeholder/aria-label
// (a pre-existing, unrelated accessibility gap — not this fix's job to
// close) — located by DOM order instead, same convention
// new-invoice-duplicate-guard.test.tsx already uses: Company Name is the
// first plain text input in the form.
async function fillClientName(container: HTMLElement, name: string) {
  const user = userEvent.setup();
  const input = container.querySelectorAll('input[type="text"], input:not([type])')[0] as HTMLInputElement;
  await user.type(input, name);
  return user;
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("NewQuotationTab — Save Quotation (no PDF, draft)", () => {
  it("allocates a real quote number on first save, and the button becomes 'Save Changes'", async () => {
    mockMeta();
    vi.spyOn(quotationApi, "getNextQuoteNumber").mockResolvedValue({ quote_no: "Q-200/12/2026", defaults: { terms: [] } });
    const saveSpy = vi.spyOn(quotationApi, "saveNewQuotation").mockResolvedValue({ quote_no: "Q-200/12/2026", status: "draft", grand_total: 0 });

    const { container } = renderWithQueryClient(<NewQuotationTab defaultCategory="Product" editQuote={null} />);
    const user = await fillClientName(container, "Incomplete Co");

    await user.click(screen.getByRole("button", { name: "Save Quotation" }));

    expect(saveSpy).toHaveBeenCalled();
    expect(await screen.findByText("Quotation saved")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Save Changes" })).toBeInTheDocument();
  });

  it("never requires a priced item, unlike Generate PDF", async () => {
    mockMeta();
    vi.spyOn(quotationApi, "getNextQuoteNumber").mockResolvedValue({ quote_no: "Q-201/12/2026", defaults: { terms: [] } });
    vi.spyOn(quotationApi, "saveNewQuotation").mockResolvedValue({ quote_no: "Q-201/12/2026", status: "draft", grand_total: 0 });

    const { container } = renderWithQueryClient(<NewQuotationTab defaultCategory="Product" editQuote={null} />);
    const user = await fillClientName(container, "No Items Yet Co");
    await user.click(screen.getByRole("button", { name: "Save Quotation" }));

    expect(screen.queryByText(/Add at least one item with price/)).not.toBeInTheDocument();
    expect(await screen.findByText("Quotation saved")).toBeInTheDocument();
  });

  it("saving again after the first save updates the SAME bound quote_no, never allocates another", async () => {
    mockMeta();
    vi.spyOn(quotationApi, "getNextQuoteNumber").mockResolvedValue({ quote_no: "Q-202/12/2026", defaults: { terms: [] } });
    const saveNewSpy = vi.spyOn(quotationApi, "saveNewQuotation").mockResolvedValue({ quote_no: "Q-202/12/2026", status: "draft", grand_total: 0 });
    const saveExistingSpy = vi.spyOn(quotationApi, "saveExistingQuotation").mockResolvedValue({ quote_no: "Q-202/12/2026", status: "draft", grand_total: 0 });

    const { container } = renderWithQueryClient(<NewQuotationTab defaultCategory="Product" editQuote={null} />);
    const user = await fillClientName(container, "Repeat Save Co");
    await user.click(screen.getByRole("button", { name: "Save Quotation" }));
    await screen.findByRole("button", { name: "Save Changes" });

    await user.click(screen.getByRole("button", { name: "Save Changes" }));

    expect(saveNewSpy).toHaveBeenCalledTimes(1);
    expect(saveExistingSpy).toHaveBeenCalledTimes(1);
    expect(saveExistingSpy.mock.calls[0][0]).toBe("Q-202/12/2026");
  });

  it("requires a client name before saving", async () => {
    mockMeta();
    vi.spyOn(quotationApi, "getNextQuoteNumber").mockResolvedValue({ quote_no: "Q-203/12/2026", defaults: { terms: [] } });
    const saveSpy = vi.spyOn(quotationApi, "saveNewQuotation");

    renderWithQueryClient(<NewQuotationTab defaultCategory="Product" editQuote={null} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Save Quotation" }));

    expect(await screen.findByText(/Client name is required/)).toBeInTheDocument();
    expect(saveSpy).not.toHaveBeenCalled();
  });
});

describe("NewQuotationTab — Generate PDF", () => {
  it("still requires a priced item", async () => {
    mockMeta();
    vi.spyOn(quotationApi, "getNextQuoteNumber").mockResolvedValue({ quote_no: "Q-210/12/2026", defaults: { terms: [] } });
    const generateSpy = vi.spyOn(quotationApi, "generateQuotation");

    const { container } = renderWithQueryClient(<NewQuotationTab defaultCategory="Product" editQuote={null} />);
    const user = await fillClientName(container, "Needs A Priced Item Co");
    await user.click(screen.getByRole("button", { name: "Generate PDF" }));

    expect(await screen.findByText(/Add at least one item with price/)).toBeInTheDocument();
    expect(generateSpy).not.toHaveBeenCalled();
  });
});

describe("NewQuotationTab — opened for edit via Past Quotations", () => {
  it("shows Editing/Save Changes immediately and edits that exact quote_no", async () => {
    mockMeta();
    vi.spyOn(quotationApi, "getNextQuoteNumber").mockResolvedValue({ quote_no: "Q-999/12/2026", defaults: { terms: [] } });
    const saveExistingSpy = vi.spyOn(quotationApi, "saveExistingQuotation").mockResolvedValue({ quote_no: "Q-170/11/2026", status: "draft", grand_total: 1180 });

    renderWithQueryClient(
      <NewQuotationTab
        defaultCategory="Product"
        editQuote={{ quote_no: "Q-170/11/2026", client_name: "Old Client", items: [{ sn_no: "", product: "OMEGA 51", description: "", qty: 1, uom: "NOS", hsn: "34031900", rate: 1000 }] }}
      />
    );

    expect(screen.getByText("Editing Quotation No:")).toBeInTheDocument();
    expect(screen.getByText("Q-170/11/2026")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save Changes" })).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Save Changes" }));

    expect(saveExistingSpy.mock.calls[0][0]).toBe("Q-170/11/2026");
    // Never the "-edit-<timestamp>" mangling this phase removed.
    expect(saveExistingSpy.mock.calls[0][0]).not.toContain("-edit-");
  });
});

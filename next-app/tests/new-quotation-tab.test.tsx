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
//
// Extended the same day with the tender desk's own blocker: the quotation
// NUMBER and DATE are editable on both New and Edit (they enter old
// quotations), so the number is no longer a read-only badge.

function mockMeta() {
  vi.spyOn(dataEntryApi, "getDataEntryMeta").mockResolvedValue(EMPTY_DATA_ENTRY_META);
  vi.spyOn(stockApi, "getStockProducts").mockResolvedValue({ products: [] });
}

function mockNextNumber(quoteNo: string) {
  return vi.spyOn(quotationApi, "getNextQuoteNumber").mockResolvedValue({
    quote_no: quoteNo,
    pattern_hint: "Q-<number>/MM/YYYY",
    today: "2026-12-02",
    defaults: { terms: [] },
  });
}

function saveResult(quoteNo: string, overrides: Partial<quotationApi.SaveQuotationResult> = {}): quotationApi.SaveQuotationResult {
  return { quote_no: quoteNo, date: "2026-12-02", status: "draft", grand_total: 0, number_warning: null, ...overrides };
}

// ClientCombobox renders a bare <input> with no placeholder/aria-label
// (a pre-existing, unrelated accessibility gap — not this fix's job to
// close) — located by DOM order instead, same convention
// new-invoice-duplicate-guard.test.tsx already uses: Company Name is the
// first plain text input in the form.
//
// The :not([aria-label]) part skips the editable Quotation No input,
// which now renders ABOVE Company Name and would otherwise be index 0.
const CLIENT_NAME_SELECTOR = 'input[type="text"]:not([aria-label]), input:not([type]):not([aria-label])';

async function fillClientName(container: HTMLElement, name: string) {
  const user = userEvent.setup();
  const input = container.querySelectorAll(CLIENT_NAME_SELECTOR)[0] as HTMLInputElement;
  await user.type(input, name);
  return user;
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("NewQuotationTab — Save Quotation (no PDF, draft)", () => {
  it("allocates a real quote number on first save, and the button becomes 'Save Changes'", async () => {
    mockMeta();
    mockNextNumber("Q-200/12/2026");
    const saveSpy = vi.spyOn(quotationApi, "saveNewQuotation").mockResolvedValue(saveResult("Q-200/12/2026"));

    const { container } = renderWithQueryClient(<NewQuotationTab defaultCategory="Product" editQuote={null} />);
    const user = await fillClientName(container, "Incomplete Co");

    await user.click(screen.getByRole("button", { name: "Save Quotation" }));

    expect(saveSpy).toHaveBeenCalled();
    expect(await screen.findByText("Quotation saved")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Save Changes" })).toBeInTheDocument();
  });

  it("never requires a priced item, unlike Generate PDF", async () => {
    mockMeta();
    mockNextNumber("Q-201/12/2026");
    vi.spyOn(quotationApi, "saveNewQuotation").mockResolvedValue(saveResult("Q-201/12/2026"));

    const { container } = renderWithQueryClient(<NewQuotationTab defaultCategory="Product" editQuote={null} />);
    const user = await fillClientName(container, "No Items Yet Co");
    await user.click(screen.getByRole("button", { name: "Save Quotation" }));

    expect(screen.queryByText(/Add at least one item with price/)).not.toBeInTheDocument();
    expect(await screen.findByText("Quotation saved")).toBeInTheDocument();
  });

  it("saving again after the first save updates the SAME bound quote_no, never allocates another", async () => {
    mockMeta();
    mockNextNumber("Q-202/12/2026");
    const saveNewSpy = vi.spyOn(quotationApi, "saveNewQuotation").mockResolvedValue(saveResult("Q-202/12/2026"));
    const saveExistingSpy = vi.spyOn(quotationApi, "saveExistingQuotation").mockResolvedValue(saveResult("Q-202/12/2026"));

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
    mockNextNumber("Q-203/12/2026");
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
    mockNextNumber("Q-210/12/2026");
    const generateSpy = vi.spyOn(quotationApi, "generateQuotation");

    const { container } = renderWithQueryClient(<NewQuotationTab defaultCategory="Product" editQuote={null} />);
    const user = await fillClientName(container, "Needs A Priced Item Co");
    await user.click(screen.getByRole("button", { name: "Generate PDF" }));

    expect(await screen.findByText(/Add at least one item with price/)).toBeInTheDocument();
    expect(generateSpy).not.toHaveBeenCalled();
  });
});

describe("NewQuotationTab — opened for edit via Past Quotations", () => {
  it("pre-fills the editable number/date and edits that exact quote_no", async () => {
    mockMeta();
    mockNextNumber("Q-999/12/2026");
    const saveExistingSpy = vi.spyOn(quotationApi, "saveExistingQuotation").mockResolvedValue(saveResult("Q-170/11/2026", { date: "2026-11-20", grand_total: 1180 }));

    renderWithQueryClient(
      <NewQuotationTab
        defaultCategory="Product"
        editQuote={{
          quote_no: "Q-170/11/2026",
          date: "2026-11-20",
          client_name: "Old Client",
          items: [{ sn_no: "", product: "OMEGA 51", description: "", qty: 1, uom: "NOS", hsn: "34031900", rate: 1000 }],
        }}
      />
    );

    // The number is the value of an editable field now, not a read-only badge.
    expect(screen.getByLabelText("Quotation number")).toHaveValue("Q-170/11/2026");
    expect(screen.getByLabelText("Quotation date")).toHaveValue("2026-11-20");
    expect(screen.getByRole("button", { name: "Save Changes" })).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Save Changes" }));

    expect(saveExistingSpy.mock.calls[0][0]).toBe("Q-170/11/2026");
    // Never the "-edit-<timestamp>" mangling this phase removed.
    expect(saveExistingSpy.mock.calls[0][0]).not.toContain("-edit-");
  });
});

// ---------------------------------------------------------------------------
// Editable quotation number + date (2026-12-02, tender desk blocker)
// ---------------------------------------------------------------------------

describe("NewQuotationTab — editable quotation number", () => {
  it("pre-fills the next auto number but lets the user overwrite it", async () => {
    mockMeta();
    mockNextNumber("Q-361/12/2026");
    const saveSpy = vi.spyOn(quotationApi, "saveNewQuotation").mockResolvedValue(saveResult("Q-120/05/2026"));

    const { container } = renderWithQueryClient(<NewQuotationTab defaultCategory="Product" editQuote={null} />);
    // findByDisplayValue, not findByLabelText — the field exists (empty)
    // from the first render, so waiting on the label would resolve before
    // the next-number peek has arrived.
    const numberField = await screen.findByDisplayValue("Q-361/12/2026");
    expect(numberField).toBe(screen.getByLabelText("Quotation number"));

    const user = await fillClientName(container, "Old Quotation Co");
    await user.clear(numberField);
    await user.type(numberField, "Q-120/05/2026");
    await user.click(screen.getByRole("button", { name: "Save Quotation" }));

    expect(saveSpy.mock.calls[0][0].quote_no).toBe("Q-120/05/2026");
  });

  it("sends a blank number when the pre-filled one was never touched, so the server allocates", async () => {
    mockMeta();
    mockNextNumber("Q-361/12/2026");
    const saveSpy = vi.spyOn(quotationApi, "saveNewQuotation").mockResolvedValue(saveResult("Q-361/12/2026"));

    const { container } = renderWithQueryClient(<NewQuotationTab defaultCategory="Product" editQuote={null} />);
    await screen.findByDisplayValue("Q-361/12/2026");
    const user = await fillClientName(container, "Untouched Number Co");
    await user.click(screen.getByRole("button", { name: "Save Quotation" }));

    // Echoing the peek back would turn it into a demand for THAT number,
    // which another desk may have taken in the meantime.
    expect(saveSpy.mock.calls[0][0].quote_no).toBe("");
  });

  it("blocks a save when the user empties the number field", async () => {
    mockMeta();
    mockNextNumber("Q-361/12/2026");
    const saveSpy = vi.spyOn(quotationApi, "saveNewQuotation");

    const { container } = renderWithQueryClient(<NewQuotationTab defaultCategory="Product" editQuote={null} />);
    const user = await fillClientName(container, "Blank Number Co");
    await user.clear(await screen.findByLabelText("Quotation number"));
    await user.click(screen.getByRole("button", { name: "Save Quotation" }));

    expect(await screen.findByText(/Quotation number is required/)).toBeInTheDocument();
    expect(saveSpy).not.toHaveBeenCalled();
  });

  it("surfaces a duplicate-number error from the server instead of silently succeeding", async () => {
    mockMeta();
    mockNextNumber("Q-361/12/2026");
    const { ApiError } = await import("@/lib/api/client");
    vi.spyOn(quotationApi, "saveNewQuotation").mockRejectedValue(new ApiError(409, { detail: "Quotation number Q-360/12/2026 already exists" }));

    const { container } = renderWithQueryClient(<NewQuotationTab defaultCategory="Product" editQuote={null} />);
    const user = await fillClientName(container, "Duplicate Co");
    const numberField = await screen.findByLabelText("Quotation number");
    await user.clear(numberField);
    await user.type(numberField, "Q-360/12/2026");
    await user.click(screen.getByRole("button", { name: "Save Quotation" }));

    expect(await screen.findByText(/already exists/)).toBeInTheDocument();
  });

  it("shows the server's pattern note as a warning, not an error — the quotation is still saved", async () => {
    mockMeta();
    mockNextNumber("Q-361/12/2026");
    vi.spyOn(quotationApi, "saveNewQuotation").mockResolvedValue(
      saveResult("WEIRD ONE", { number_warning: "This number does not match the usual pattern (Q-<number>/MM/YYYY) — it has been saved as entered." })
    );

    const { container } = renderWithQueryClient(<NewQuotationTab defaultCategory="Product" editQuote={null} />);
    const user = await fillClientName(container, "Odd Format Co");
    const numberField = await screen.findByLabelText("Quotation number");
    await user.clear(numberField);
    await user.type(numberField, "WEIRD ONE");
    await user.click(screen.getByRole("button", { name: "Save Quotation" }));

    const note = await screen.findByText(/does not match the usual pattern/);
    expect(note).toBeInTheDocument();
    expect(note).toHaveTextContent("Quotation saved");
    // A success-with-a-note must not be reported as a failure.
    expect(note).not.toHaveAttribute("role", "alert");
  });

  it("renumbering an existing quotation rebinds to the NEW number for the next save", async () => {
    mockMeta();
    mockNextNumber("Q-999/12/2026");
    const saveExistingSpy = vi.spyOn(quotationApi, "saveExistingQuotation").mockResolvedValue(saveResult("Q-171/11/2026", { date: "2026-11-20" }));

    renderWithQueryClient(
      <NewQuotationTab defaultCategory="Product" editQuote={{ quote_no: "Q-170/11/2026", date: "2026-11-20", client_name: "Old Client" }} />
    );

    const user = userEvent.setup();
    const numberField = screen.getByLabelText("Quotation number");
    await user.clear(numberField);
    await user.type(numberField, "Q-171/11/2026");
    await user.click(screen.getByRole("button", { name: "Save Changes" }));

    // First save still addresses the entry by the number it HAD, and asks
    // for the new one in the body.
    expect(saveExistingSpy.mock.calls[0][0]).toBe("Q-170/11/2026");
    expect(saveExistingSpy.mock.calls[0][1].quote_no).toBe("Q-171/11/2026");

    await screen.findByText("Quotation saved");
    await user.click(screen.getByRole("button", { name: "Save Changes" }));

    // The second save must address it by the NEW number — otherwise it
    // would 404 (or worse, hit whatever later takes the old number).
    expect(saveExistingSpy.mock.calls[1][0]).toBe("Q-171/11/2026");
  });
});

describe("NewQuotationTab — editable quotation date", () => {
  it("pre-fills today but sends the date the user typed for an old quotation", async () => {
    mockMeta();
    mockNextNumber("Q-361/12/2026");
    const saveSpy = vi.spyOn(quotationApi, "saveNewQuotation").mockResolvedValue(saveResult("Q-361/12/2026", { date: "2026-05-08" }));

    const { container } = renderWithQueryClient(<NewQuotationTab defaultCategory="Product" editQuote={null} />);
    const dateField = await screen.findByDisplayValue("2026-12-02");
    expect(dateField).toBe(screen.getByLabelText("Quotation date"));

    const user = await fillClientName(container, "Backdated Co");
    await user.clear(dateField);
    await user.type(dateField, "2026-05-08");
    await user.click(screen.getByRole("button", { name: "Save Quotation" }));

    expect(saveSpy.mock.calls[0][0].quote_date).toBe("2026-05-08");
  });
});

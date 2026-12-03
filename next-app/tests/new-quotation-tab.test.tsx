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
    defaults: { terms: [], terms_service: [] },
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

// ---------------------------------------------------------------------------
// Multiple service lines (2026-12-03) — new capability, not a regression.
// Role-reachability of this component (md/desk1/desk2 only) is unchanged
// and already covered by role-permissions-contract.test.ts / nav-config —
// this component itself has no role branching at all, so these tests
// exercise the behavior once rather than three times for no real coverage.
// ---------------------------------------------------------------------------

async function fillServiceLine(user: ReturnType<typeof userEvent.setup>, line: number, values: { type?: string; qty?: number; rate?: number }) {
  if (values.type !== undefined) await user.type(screen.getByLabelText(`Service type, line ${line}`), values.type);
  if (values.qty !== undefined) {
    const qtyField = screen.getByLabelText(`Quantity, line ${line}`);
    await user.clear(qtyField);
    await user.type(qtyField, String(values.qty));
  }
  if (values.rate !== undefined) {
    const rateField = screen.getByLabelText(`Rate, line ${line}`);
    await user.clear(rateField);
    await user.type(rateField, String(values.rate));
  }
}

describe("NewQuotationTab — Service quotations with multiple lines", () => {
  it("shows '+ Add Item' for a brand-new Service quotation, same as Product", async () => {
    mockMeta();
    mockNextNumber("Q-400/12/2026");

    renderWithQueryClient(<NewQuotationTab defaultCategory="Service" editQuote={null} />);

    expect(await screen.findByRole("button", { name: /Add Item/ })).toBeInTheDocument();
    expect(screen.getByLabelText("Service type, line 1")).toBeInTheDocument();
    expect(screen.queryByLabelText("Service type, line 2")).not.toBeInTheDocument();
  });

  it("Add Item grows the list and the remove button shrinks it, keeping the other lines", async () => {
    mockMeta();
    mockNextNumber("Q-401/12/2026");
    const user = userEvent.setup();

    renderWithQueryClient(<NewQuotationTab defaultCategory="Service" editQuote={null} />);
    await fillServiceLine(user, 1, { type: "Energy Audit" });

    await user.click(screen.getByRole("button", { name: /Add Item/ }));
    await user.click(screen.getByRole("button", { name: /Add Item/ }));
    expect(screen.getByLabelText("Service type, line 3")).toBeInTheDocument();

    await user.click(screen.getByLabelText("Remove line 2"));
    expect(screen.queryByLabelText("Service type, line 3")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Service type, line 1")).toHaveValue("Energy Audit");
  });

  it("saving a 3-line service quotation sends all 3 lines, category Service, no P&F", async () => {
    mockMeta();
    mockNextNumber("Q-402/12/2026");
    const saveSpy = vi.spyOn(quotationApi, "saveNewQuotation").mockResolvedValue(saveResult("Q-402/12/2026"));
    const user = userEvent.setup();

    const { container } = renderWithQueryClient(<NewQuotationTab defaultCategory="Service" editQuote={null} />);
    await fillClientName(container, "Three Line Services Co");

    await fillServiceLine(user, 1, { type: "Energy Audit", qty: 2, rate: 5000 });
    await user.click(screen.getByRole("button", { name: /Add Item/ }));
    await fillServiceLine(user, 2, { type: "Safety Audit", qty: 1, rate: 8000 });
    await user.click(screen.getByRole("button", { name: /Add Item/ }));
    await fillServiceLine(user, 3, { type: "AMC", qty: 4, rate: 1500 });

    await user.click(screen.getByRole("button", { name: "Save Quotation" }));

    expect(await screen.findByText("Quotation saved")).toBeInTheDocument();
    const payload = saveSpy.mock.calls[0][0];
    expect(payload.category).toBe("Service");
    expect(payload.items).toHaveLength(3);
    expect(payload.items.map((i) => i.product)).toEqual(["Energy Audit", "Safety Audit", "AMC"]);
    expect(payload.items.map((i) => i.qty)).toEqual([2, 1, 4]);
    expect(payload.items.map((i) => i.rate)).toEqual([5000, 8000, 1500]);
    expect(payload.add_pf).toBe(false);
  });

  it("reopening an old single-line service quotation shows exactly that one line, unchanged", async () => {
    mockMeta();
    mockNextNumber("Q-999/12/2026");
    vi.spyOn(quotationApi, "saveExistingQuotation").mockResolvedValue(saveResult("Q-300/11/2026"));

    renderWithQueryClient(
      <NewQuotationTab
        defaultCategory="Service"
        editQuote={{
          quote_no: "Q-300/11/2026",
          date: "2026-11-10",
          client_name: "Old AMC Client",
          category: "Service",
          items: [{ sn_no: "", product: "AMC", description: "AMC", qty: 1, uom: "Service", hsn: "9987", rate: 24000 }],
        }}
      />
    );

    expect(screen.getByLabelText("Service type, line 1")).toHaveValue("AMC");
    expect(screen.queryByLabelText("Service type, line 2")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save Changes" })).toBeInTheDocument();
  });

  it("Generate PDF succeeds with multiple service lines and downloads the file", async () => {
    mockMeta();
    mockNextNumber("Q-403/12/2026");
    if (!("createObjectURL" in URL)) (URL as unknown as { createObjectURL: unknown }).createObjectURL = () => "blob:fake-url";
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:fake-url");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    const generateSpy = vi.spyOn(quotationApi, "generateQuotation").mockResolvedValue({
      blob: new Blob(["pdf"], { type: "application/pdf" }),
      filename: "Quotation_Q-403_12_2026.pdf",
      quoteNo: "Q-403/12/2026",
      numberWarning: null,
    });
    const user = userEvent.setup();

    const { container } = renderWithQueryClient(<NewQuotationTab defaultCategory="Service" editQuote={null} />);
    await fillClientName(container, "PDF Services Co");
    await fillServiceLine(user, 1, { type: "Energy Audit", qty: 1, rate: 10000 });
    await user.click(screen.getByRole("button", { name: /Add Item/ }));
    await fillServiceLine(user, 2, { type: "AMC", qty: 1, rate: 24000 });

    await user.click(screen.getByRole("button", { name: "Generate PDF" }));

    expect(await screen.findByText("PDF generated")).toBeInTheDocument();
    expect(generateSpy.mock.calls[0][0].items).toHaveLength(2);
  });
});

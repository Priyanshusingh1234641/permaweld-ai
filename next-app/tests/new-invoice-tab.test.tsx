import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { NewInvoiceTab } from "@/components/invoices/new-invoice-tab";
import * as invoicesApi from "@/lib/api/invoices";
import * as dataEntryApi from "@/lib/api/data-entry";
import * as stockApi from "@/lib/api/stock";
import { EMPTY_DATA_ENTRY_META } from "@/types/data-entry";
import type { InvoiceAwarded } from "@/types/invoices";
import { CLIENT_INPUT_SELECTOR, fillInvoice, invoiceResult, mockInvoiceDeps } from "./new-invoice-duplicate-guard.test";

// Sales Invoices — Mani's 21 May 2026 email, PART 4. The screen this
// replaces had a read-only invoice number, no address/city/pincode/state
// code/GSTIN/P.O. date/Type of Supply, no HSN/SAC, no amount in words, no
// payment status, and a "Link to PO" dropdown that only listed awards
// which already had a P.O. number.

function awardedRow(over: Partial<InvoiceAwarded> = {}): InvoiceAwarded {
  return {
    offer_no: "Q-360/12/2026",
    client_name: "JA Engineering",
    address: "Peenya Industrial Area",
    city: "Bengaluru",
    state: "Maharashtra",
    state_code: "27",
    client_gstin: "27AADCP6488R1Z9",
    category: "Product",
    type_of_supply: "OMEGA 51",
    po_no: "PO-7788",
    po_date: "2026-11-30",
    awarded_value: 118000,
    invoiced_count: 0,
    invoiced_total: 0,
    ...over,
  };
}

async function pickAward(offerNo = "Q-360/12/2026") {
  const user = userEvent.setup();
  const row = await screen.findByRole("button", {
    name: new RegExp(offerNo.replace(/[/\\^$*+?.()|[\]{}]/g, "\\$&")),
  });
  await user.click(row);
  return user;
}

async function setLine(user: ReturnType<typeof userEvent.setup>, qty: string, price: string) {
  const qtyBox = screen.getByLabelText("Quantity for line 1");
  const priceBox = screen.getByLabelText("Per unit price for line 1");
  await user.clear(qtyBox);
  await user.type(qtyBox, qty);
  await user.clear(priceBox);
  await user.type(priceBox, price);
}

beforeEach(mockInvoiceDeps);
afterEach(() => {
  vi.restoreAllMocks();
});

describe("NewInvoiceTab — picking an awarded entry", () => {
  it("lists awards with client, P.O. and value, and shows awards with no P.O. too", async () => {
    vi.spyOn(invoicesApi, "getInvoiceAwarded").mockResolvedValue({
      rows: [awardedRow(), awardedRow({ offer_no: "Q-359/11/2026", po_no: "" })],
    });
    renderWithQueryClient(<NewInvoiceTab />);

    const first = await screen.findByRole("button", { name: /Q-360\/12\/2026/ });
    expect(first).toHaveTextContent("JA Engineering");
    expect(first).toHaveTextContent("PO-7788");
    expect(first).toHaveTextContent("1,18,000");
    // The old screen filtered these out entirely, so they could never be invoiced.
    const noPo = await screen.findByRole("button", { name: /Q-359\/11\/2026/ });
    expect(noPo).toHaveTextContent("not recorded");
  });

  it("auto-fills client, address, state, GSTIN, P.O. and type of supply", async () => {
    vi.spyOn(invoicesApi, "getInvoiceAwarded").mockResolvedValue({ rows: [awardedRow()] });
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await pickAward();

    expect((container.querySelectorAll(CLIENT_INPUT_SELECTOR)[0] as HTMLInputElement).value).toBe("JA Engineering");
    expect(screen.getByLabelText("Address")).toHaveValue("Peenya Industrial Area");
    expect(screen.getByLabelText("City")).toHaveValue("Bengaluru");
    expect(screen.getByLabelText("State")).toHaveValue("Maharashtra");
    expect(screen.getByLabelText("Client GSTIN")).toHaveValue("27AADCP6488R1Z9");
    expect(screen.getByLabelText("PO number")).toHaveValue("PO-7788");
    expect(screen.getByLabelText("PO date")).toHaveValue("2026-11-30");
    expect(screen.getByLabelText("Type of supply or service")).toHaveValue("OMEGA 51");
  });

  it("warns when the award has already been invoiced", async () => {
    vi.spyOn(invoicesApi, "getInvoiceAwarded").mockResolvedValue({
      rows: [awardedRow({ invoiced_count: 2, invoiced_total: 50000 })],
    });
    renderWithQueryClient(<NewInvoiceTab />);
    expect(await screen.findByText(/2 invoices already/)).toBeInTheDocument();
  });

  it("filters the award list by the search box", async () => {
    vi.spyOn(invoicesApi, "getInvoiceAwarded").mockResolvedValue({
      rows: [awardedRow(), awardedRow({ offer_no: "Q-359/11/2026", client_name: "Hikal Limited" })],
    });
    renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByRole("button", { name: /Q-360/ });

    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Search awarded entries"), "Hikal");

    expect(screen.queryByRole("button", { name: /Q-360/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Q-359/ })).toBeInTheDocument();
  });

  it("sends the offer_no so the invoice is linked to the chain", async () => {
    vi.spyOn(invoicesApi, "getInvoiceAwarded").mockResolvedValue({ rows: [awardedRow()] });
    const save = vi.spyOn(invoicesApi, "createInvoice").mockResolvedValue(invoiceResult());
    renderWithQueryClient(<NewInvoiceTab />);
    const user = await pickAward();

    await user.type(screen.getByLabelText("Description for line 1"), "Omega 51");
    await setLine(user, "2", "1000");
    await user.click(screen.getByText("Save Invoice"));

    await waitFor(() => expect(save.mock.calls[0][0]).toMatchObject({ offer_no: "Q-360/12/2026" }));
  });

  it("says so plainly when there are no awards yet", async () => {
    renderWithQueryClient(<NewInvoiceTab />);
    expect(await screen.findByText(/No awarded entries yet/)).toBeInTheDocument();
  });
});

describe("NewInvoiceTab — invoice number and state code", () => {
  it("pre-fills the next number but lets the user overwrite it", async () => {
    const save = vi.spyOn(invoicesApi, "createInvoice").mockResolvedValue(invoiceResult());
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    const numberField = await screen.findByDisplayValue("PWL/INV/2026/001");
    expect(numberField).toBe(screen.getByLabelText("Invoice number"));

    const user = userEvent.setup();
    await user.clear(numberField);
    await user.type(numberField, "PWL/INV/2026/999");
    await fillInvoice(container, user);
    await user.click(screen.getByText("Save Invoice"));

    await waitFor(() => expect(save.mock.calls[0][0].invoice_no).toBe("PWL/INV/2026/999"));
  });

  it("blocks a save when the number is emptied", async () => {
    const save = vi.spyOn(invoicesApi, "createInvoice");
    renderWithQueryClient(<NewInvoiceTab />);
    const user = userEvent.setup();
    // Wait for the fetched number to actually land first: clear() on an
    // already-empty input fires no change event, so the override would
    // stay null and the field would re-fill when the query resolved.
    await user.clear(await screen.findByDisplayValue("PWL/INV/2026/001"));
    await user.click(screen.getByText("Save Invoice"));

    expect(await screen.findByText(/Invoice number is required/)).toBeInTheDocument();
    expect(save).not.toHaveBeenCalled();
  });

  it("fills the state code from the state and keeps it read-only", async () => {
    renderWithQueryClient(<NewInvoiceTab />);
    await waitFor(() => expect(screen.getByLabelText("State code")).toHaveValue("29"));
    expect(screen.getByLabelText("State code")).toHaveAttribute("readonly");

    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("State"), "Tamil Nadu");
    await waitFor(() => expect(screen.getByLabelText("State code")).toHaveValue("33"));
  });
});

describe("NewInvoiceTab — live GST totals", () => {
  it("Karnataka billing shows CGST + SGST and the right grand total", async () => {
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");
    const user = userEvent.setup();
    await fillInvoice(container, user); // 1 x 500
    await setLine(user, "2", "1000"); // subtotal 2000

    await waitFor(() => expect(screen.getByTestId("subtotal")).toHaveTextContent("2,000"));
    expect(screen.getByTestId("cgst")).toHaveTextContent("180");
    expect(screen.getByTestId("sgst")).toHaveTextContent("180");
    expect(screen.getByTestId("gst-amount")).toHaveTextContent("360");
    expect(screen.getByTestId("grand-total")).toHaveTextContent("2,360");
    expect(screen.queryByTestId("igst")).not.toBeInTheDocument();
  });

  it("switches to IGST by itself when the state changes", async () => {
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");
    const user = userEvent.setup();
    await fillInvoice(container, user);
    await setLine(user, "2", "1000");
    await waitFor(() => expect(screen.getByTestId("cgst")).toBeInTheDocument());

    await user.selectOptions(screen.getByLabelText("State"), "Maharashtra");

    await waitFor(() => expect(screen.getByTestId("igst")).toHaveTextContent("360"));
    expect(screen.queryByTestId("cgst")).not.toBeInTheDocument();
    expect(screen.getByTestId("grand-total")).toHaveTextContent("2,360");
  });

  it("turning Apply GST off removes all tax and hides the rate dropdown", async () => {
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");
    const user = userEvent.setup();
    await fillInvoice(container, user);
    await setLine(user, "2", "1000");
    await waitFor(() => expect(screen.getByTestId("grand-total")).toHaveTextContent("2,360"));

    await user.click(screen.getByLabelText("Apply GST"));

    await waitFor(() => expect(screen.getByTestId("gst-amount")).toHaveTextContent("0"));
    expect(screen.getByTestId("grand-total")).toHaveTextContent("2,000");
    expect(screen.queryByLabelText("GST rate")).not.toBeInTheDocument();
    expect(screen.getByText(/No tax will be charged/)).toBeInTheDocument();
  });

  it("the rate dropdown offers every rate and recalculates", async () => {
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");
    const user = userEvent.setup();
    await fillInvoice(container, user);
    await setLine(user, "2", "1000");

    const rate = await screen.findByLabelText("GST rate");
    expect(Array.from(rate.querySelectorAll("option")).map((o) => o.textContent)).toEqual([
      "0%", "5%", "12%", "18%", "28%",
    ]);

    await user.selectOptions(rate, "5");
    await waitFor(() => expect(screen.getByTestId("gst-amount")).toHaveTextContent("100"));
    expect(screen.getByTestId("grand-total")).toHaveTextContent("2,100");
  });

  it("shows the grand total in words, in Indian format", async () => {
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");
    const user = userEvent.setup();
    await fillInvoice(container, user);
    await setLine(user, "1", "100000");
    await user.click(screen.getByLabelText("Apply GST")); // off, so the total is exactly 1,00,000

    await waitFor(() =>
      expect(screen.getByTestId("grand-total-words")).toHaveTextContent("Rupees One Lakh Only")
    );
  });

  it("shows a per-line total for each row", async () => {
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");
    const user = userEvent.setup();
    await fillInvoice(container, user);
    await setLine(user, "3", "33.333");

    await waitFor(() => expect(screen.getByTestId("line-total-0")).toHaveTextContent("100"));
  });
});

describe("NewInvoiceTab — line items", () => {
  it("adds and removes rows, but never removes the last one", async () => {
    renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");
    const user = userEvent.setup();

    await user.click(screen.getByText(/Add Item/));
    expect(screen.getByLabelText("Description for line 2")).toBeInTheDocument();

    await user.click(screen.getByLabelText("Remove line 2"));
    expect(screen.queryByLabelText("Description for line 2")).not.toBeInTheDocument();

    // Removing the only remaining row would leave nothing to type into.
    await user.click(screen.getByLabelText("Remove line 1"));
    expect(screen.getByLabelText("Description for line 1")).toBeInTheDocument();
  });

  it("sends HSN/SAC per line when given, and it stays optional", async () => {
    const save = vi.spyOn(invoicesApi, "createInvoice").mockResolvedValue(invoiceResult());
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");
    const user = userEvent.setup();
    await fillInvoice(container, user);
    await user.type(screen.getByLabelText("HSN or SAC for line 1"), "34031900");
    await user.click(screen.getByText("Save Invoice"));

    await waitFor(() => expect(save.mock.calls[0][0].items[0]).toMatchObject({ hsn: "34031900" }));
  });
});

describe("NewInvoiceTab — payment status", () => {
  it("defaults to Unpaid and hides the amount fields", async () => {
    renderWithQueryClient(<NewInvoiceTab />);
    await waitFor(() => expect(screen.getByLabelText("Payment status")).toHaveValue("Unpaid"));
    expect(screen.queryByLabelText("Amount paid")).not.toBeInTheDocument();
  });

  it("shows amount and date once it is not Unpaid, and sends them", async () => {
    const save = vi.spyOn(invoicesApi, "createInvoice").mockResolvedValue(invoiceResult());
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");
    const user = userEvent.setup();
    await fillInvoice(container, user);

    await user.selectOptions(screen.getByLabelText("Payment status"), "Partly paid");
    const amount = screen.getByLabelText("Amount paid");
    await user.clear(amount);
    await user.type(amount, "250");
    await user.type(screen.getByLabelText("Payment date"), "2026-12-03");
    await user.click(screen.getByText("Save Invoice"));

    await waitFor(() =>
      expect(save.mock.calls[0][0]).toMatchObject({ payment_status: "Partly paid", paid_amount: 250, paid_date: "2026-12-03" })
    );
  });

  it("refuses Partly paid with no amount", async () => {
    const save = vi.spyOn(invoicesApi, "createInvoice");
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");
    const user = userEvent.setup();
    await fillInvoice(container, user);
    await user.selectOptions(screen.getByLabelText("Payment status"), "Partly paid");
    await user.click(screen.getByText("Save Invoice"));

    expect(await screen.findByText(/Enter how much has been paid/)).toBeInTheDocument();
    expect(save).not.toHaveBeenCalled();
  });
});

describe("NewInvoiceTab — validation and results", () => {
  it("requires a client name", async () => {
    const save = vi.spyOn(invoicesApi, "createInvoice");
    renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");
    const user = userEvent.setup();
    await user.click(screen.getByText("Save Invoice"));

    expect(await screen.findByText(/Client name is required/)).toBeInTheDocument();
    expect(save).not.toHaveBeenCalled();
  });

  it("requires at least one priced item", async () => {
    const save = vi.spyOn(invoicesApi, "createInvoice");
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");
    const user = userEvent.setup();
    const clientInput = container.querySelectorAll(CLIENT_INPUT_SELECTOR)[0] as HTMLInputElement;
    await user.type(clientInput, "Some Co");
    await user.click(screen.getByText("Save Invoice"));

    expect(await screen.findByText(/Add at least one item with quantity and price/)).toBeInTheDocument();
    expect(save).not.toHaveBeenCalled();
  });

  it("reports the grand total in words on success", async () => {
    vi.spyOn(invoicesApi, "createInvoice").mockResolvedValue(
      invoiceResult({ grand_total: 590, grand_total_in_words: "Rupees Five Hundred Ninety Only" })
    );
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");
    const user = userEvent.setup();
    await fillInvoice(container, user);
    await user.click(screen.getByText("Save Invoice"));

    expect(await screen.findByText(/Rupees Five Hundred Ninety Only/)).toBeInTheDocument();
  });

  it("surfaces a GSTIN state-mismatch as a warning, not an error — the invoice is saved", async () => {
    vi.spyOn(invoicesApi, "createInvoice").mockResolvedValue(
      invoiceResult({ gstin_warning: "This GSTIN belongs to state code 27 (Maharashtra), but the selected state is Karnataka (29). Saved as entered — please check it is correct." })
    );
    const { container } = renderWithQueryClient(<NewInvoiceTab />);
    await screen.findByDisplayValue("PWL/INV/2026/001");
    const user = userEvent.setup();
    await fillInvoice(container, user);
    await user.click(screen.getByText("Save Invoice"));

    const note = await screen.findByText(/Saved as entered/);
    expect(note).toBeInTheDocument();
    expect(note).not.toHaveAttribute("role", "alert");
  });
});

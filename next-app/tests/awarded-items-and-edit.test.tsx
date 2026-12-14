// Awarded autofill + edit — Mani's bug report, 2026-12-14.
//
// The backend half is pinned hermetically by
// tests/test_awarded_edit_and_autofill.py. These cover the half Mani
// actually sees: that picking a quotation fills EVERY line (service and
// product), and that an existing entry can be edited and saved through
// the PUT path rather than the md-only replace path.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { AddAwardedTab } from "@/components/tender/add-awarded-tab";
import { AwardedTab } from "@/components/tender/awarded-tab";
import { useAuthStore } from "@/stores/auth-store";
import * as tenderApi from "@/lib/api/tender";
import type { OfferOption } from "@/lib/api/tender";
import type { AwardedLineItem, AwardedRecord } from "@/types/tender";
import { EMPTY_AWARDED } from "@/types/tender";

const SERVICE_ITEMS: AwardedLineItem[] = [
  { sn_no: 1, product: "Energy Audit", description: "Plant-wide energy audit", hsn_sac: "998346", qty: "4", uom: "Per Valve", rate: "15000", amount: 60000 },
  { sn_no: 2, product: "Safety Audit", description: "Annual safety review", hsn_sac: "998346", qty: "2", uom: "Per Day", rate: "12000", amount: 24000 },
  { sn_no: 3, product: "AMC", description: "Yearly maintenance contract", hsn_sac: "998719", qty: "1", uom: "Lump Sum", rate: "16000", amount: 16000 },
];

const PRODUCT_ITEMS: AwardedLineItem[] = [
  { sn_no: 1, product: "OMEGA 85 5KG", description: "Welding alloy", hsn_sac: "83119000", qty: "10", uom: "KG", rate: "4000", amount: 40000 },
  { sn_no: 2, product: "MAGNA 303", description: "Electrode", hsn_sac: "83119000", qty: "5", uom: "NOS", rate: "2000", amount: 10000 },
];

function offer(over: Partial<OfferOption> = {}): OfferOption {
  return {
    offer_no: "TEST-SVC-001",
    source: "quotation",
    client_name: "Test Service Client",
    address: "1 Test Road",
    city: "Bengaluru",
    state: "Karnataka",
    gstin: "",
    date: "2026-12-14",
    value: 118000,
    category: "Service",
    // Stated by default; the follow-up cases below override it to false
    // to cover a source record that records no category (Q-007's shape).
    category_stated: true,
    status: "Final",
    owner_role: "desk2",
    already_awarded: false,
    items: SERVICE_ITEMS,
    ...over,
  };
}

function mockApis(options: OfferOption[], awardedRows: unknown[] = []) {
  vi.spyOn(tenderApi, "getTenderMeta").mockResolvedValue({
    states: ["Karnataka", "Maharashtra"],
    state_codes: { Karnataka: "29", Maharashtra: "27" },
    next_offer_no: "PWL/OFF/2026/004",
  });
  vi.spyOn(tenderApi, "getOfferOptions").mockResolvedValue({ options });
  vi.spyOn(tenderApi, "getAwardedTenders").mockResolvedValue({ rows: awardedRows as never });
}

async function pick(label: string) {
  const user = userEvent.setup();
  const button = await screen.findByRole("button", {
    name: new RegExp(label.replace(/[/\\^$*+?.()|[\]{}]/g, "\\$&")),
  });
  await user.click(button);
  return user;
}

beforeEach(() => {
  useAuthStore.getState().setSession("t", { username: "mani", role: "desk2", name: "Mani" });
});

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.getState().clearSession();
});

describe("Bug 1 — picking a quotation fills every line", () => {
  it("fills all three SERVICE lines, not just the header", async () => {
    mockApis([offer()]);
    renderWithQueryClient(<AddAwardedTab />);
    await pick("TEST-SVC-001");

    // The bug: these three were all blank. Queried by line label, not by
    // display value — line 1 is deliberately ALSO copied into the "Type
    // of Audit" summary box, so "Energy Audit" legitimately appears twice.
    expect(await screen.findByLabelText("Service type for line 1")).toHaveValue("Energy Audit");
    expect(screen.getByLabelText("Service type for line 2")).toHaveValue("Safety Audit");
    expect(screen.getByLabelText("Service type for line 3")).toHaveValue("AMC");
  });

  it("fills each service line's description, SAC, qty, unit and rate", async () => {
    mockApis([offer()]);
    renderWithQueryClient(<AddAwardedTab />);
    await pick("TEST-SVC-001");

    expect(await screen.findByDisplayValue("Plant-wide energy audit")).toBeInTheDocument();
    expect(screen.getByDisplayValue("Annual safety review")).toBeInTheDocument();
    // SAC — the field the Service section needs and never had.
    expect(screen.getByLabelText("SAC code for line 1")).toHaveValue("998346");
    expect(screen.getByLabelText("SAC code for line 3")).toHaveValue("998719");
    expect(screen.getByLabelText("Quantity for line 1")).toHaveValue("4");
    expect(screen.getByLabelText("Unit for line 1")).toHaveValue("Per Valve");
    expect(screen.getByLabelText("Unit for line 3")).toHaveValue("Lump Sum");
    expect(screen.getByLabelText("Rate for line 2")).toHaveValue("12000");
  });

  it("fills PRODUCT lines too, and labels the code column HSN", async () => {
    mockApis([offer({ offer_no: "TEST-PRD-001", category: "Product", items: PRODUCT_ITEMS })]);
    renderWithQueryClient(<AddAwardedTab />);
    await pick("TEST-PRD-001");

    expect(await screen.findByLabelText("Product for line 1")).toHaveValue("OMEGA 85 5KG");
    expect(screen.getByLabelText("Product for line 2")).toHaveValue("MAGNA 303");
    expect(screen.getByLabelText("HSN code for line 1")).toHaveValue("83119000");
    expect(screen.getByLabelText("Unit for line 2")).toHaveValue("NOS");
  });

  it("still fills the single-line summary boxes, so nothing downstream changes", async () => {
    mockApis([offer()]);
    renderWithQueryClient(<AddAwardedTab />);
    await pick("TEST-SVC-001");

    // Line 1 summarised into the pre-existing fields.
    expect(await screen.findByLabelText("Type of audit")).toHaveValue("Energy Audit");
    expect(screen.getByLabelText("Number of audits")).toHaveValue("4");
  });

  it("sends every line to the backend on save", async () => {
    mockApis([offer()]);
    const save = vi.spyOn(tenderApi, "saveAwardedTender").mockResolvedValue({
      status: "ok", offer_no: "TEST-SVC-001", replaced: false, linked_status_updated: ["quotation"],
    });
    renderWithQueryClient(<AddAwardedTab />);
    const user = await pick("TEST-SVC-001");
    await user.click(screen.getByRole("button", { name: /save awarded entry/i }));

    const sent = save.mock.calls[0][0];
    expect(sent.items).toHaveLength(3);
    expect(sent.items.map((i) => i.product)).toEqual(["Energy Audit", "Safety Audit", "AMC"]);
    expect(sent.items[2].hsn_sac).toBe("998719");
  });

  it("a quotation with no lines shows an honest empty state, not a blank table", async () => {
    mockApis([offer({ items: [] })]);
    renderWithQueryClient(<AddAwardedTab />);
    await pick("TEST-SVC-001");
    expect(await screen.findByText(/No line items/i)).toBeInTheDocument();
  });

  it("a line can be added and removed by hand", async () => {
    mockApis([offer({ items: [] })]);
    renderWithQueryClient(<AddAwardedTab />);
    const user = await pick("TEST-SVC-001");

    await user.click(screen.getByRole("button", { name: /\+ add line/i }));
    expect(await screen.findByLabelText("Service type for line 1")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /remove line 1/i }));
    expect(await screen.findByText(/No line items/i)).toBeInTheDocument();
  });
});

describe("Bug 2 — an awarded entry can be edited after saving", () => {
  const saved: AwardedRecord = {
    ...EMPTY_AWARDED,
    offer_no: "TEST-SVC-001",
    category: "Service",
    client_name: "Test Service Client",
    awarded_value: 118000,
    po_no: "PO-1",
    po_date: "2026-12-14",
    items: SERVICE_ITEMS,
  };

  it("desk2 sees an Edit button on the awarded list", async () => {
    mockApis([], [saved]);
    renderWithQueryClient(<AwardedTab />);
    expect(await screen.findByRole("button", { name: /edit awarded entry TEST-SVC-001/i })).toBeInTheDocument();
  });

  it("a read-only role is offered no Edit button", async () => {
    // desk1 reads this list to raise an invoice but may not write. The
    // backend refuses regardless — this is the convenience half.
    useAuthStore.getState().setSession("t", { username: "lijo", role: "desk1", name: "Lijo" });
    mockApis([], [saved]);
    renderWithQueryClient(<AwardedTab />);
    expect(await screen.findByText(/TEST-SVC-001/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /edit awarded entry/i })).not.toBeInTheDocument();
  });

  it("clicking Edit loads the saved record, including its line items", async () => {
    mockApis([], [saved]);
    renderWithQueryClient(<AwardedTab />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /edit awarded entry TEST-SVC-001/i }));

    expect(await screen.findByText(/Editing awarded entry/i)).toBeInTheDocument();
    expect(screen.getByLabelText("Awarded value")).toHaveValue(118000);
    // The lines came back too — an edit that silently dropped them
    // would wipe the award on save.
    expect(screen.getByLabelText("Service type for line 1")).toHaveValue("Energy Audit");
    expect(screen.getByLabelText("Service type for line 3")).toHaveValue("AMC");
  });

  it("saving an edit uses the PUT path, not the md-only replace path", async () => {
    mockApis([], [saved]);
    const update = vi
      .spyOn(tenderApi, "updateAwardedTender")
      .mockResolvedValue({ status: "ok", offer_no: "TEST-SVC-001", updated: true });
    const save = vi.spyOn(tenderApi, "saveAwardedTender");

    renderWithQueryClient(<AwardedTab />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /edit awarded entry TEST-SVC-001/i }));

    const value = await screen.findByLabelText("Awarded value");
    await user.clear(value);
    await user.type(value, "125000");
    await user.click(screen.getByRole("button", { name: /save changes/i }));

    expect(update).toHaveBeenCalledTimes(1);
    expect(update.mock.calls[0][0]).toBe("TEST-SVC-001");
    expect(update.mock.calls[0][1].awarded_value).toBe(125000);
    // The create/replace endpoint must NOT be what an edit calls — that
    // one refuses desk2 outright for an existing entry.
    expect(save).not.toHaveBeenCalled();
  });

  it("an edited line item is sent with the update", async () => {
    mockApis([], [saved]);
    const update = vi
      .spyOn(tenderApi, "updateAwardedTender")
      .mockResolvedValue({ status: "ok", offer_no: "TEST-SVC-001", updated: true });

    renderWithQueryClient(<AwardedTab />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /edit awarded entry TEST-SVC-001/i }));

    const qty = await screen.findByLabelText("Quantity for line 1");
    await user.clear(qty);
    await user.type(qty, "6");
    await user.click(screen.getByRole("button", { name: /save changes/i }));

    expect(update.mock.calls[0][1].items[0].qty).toBe("6");
    expect(update.mock.calls[0][1].items).toHaveLength(3);
  });

  it("the offer number cannot be changed while editing", async () => {
    // It identifies the record and its links to the quotation and any
    // invoices raised against it.
    mockApis([], [saved]);
    renderWithQueryClient(<AwardedTab />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /edit awarded entry TEST-SVC-001/i }));
    expect(await screen.findByLabelText("Offer number")).toHaveAttribute("readonly");
  });

  it("the user is told the change was recorded in the audit log", async () => {
    mockApis([], [saved]);
    vi.spyOn(tenderApi, "updateAwardedTender").mockResolvedValue({
      status: "ok", offer_no: "TEST-SVC-001", updated: true,
    });
    renderWithQueryClient(<AwardedTab />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /edit awarded entry TEST-SVC-001/i }));
    await user.click(await screen.findByRole("button", { name: /save changes/i }));
    expect(await screen.findByText(/recorded in the audit log/i)).toBeInTheDocument();
    // The form must not navigate away on success: doing so unmounts the
    // confirmation, and the user sees the edit disappear with no word
    // that it saved. Leaving is their decision.
    expect(await screen.findByRole("button", { name: /back to list/i })).toBeInTheDocument();
  });

  it("a backend refusal is shown rather than a false success", async () => {
    mockApis([], [saved]);
    vi.spyOn(tenderApi, "updateAwardedTender").mockRejectedValue(
      Object.assign(new Error("Forbidden"), { response: { status: 403, data: { error: "role desk1 may not write awarded" } } })
    );
    renderWithQueryClient(<AwardedTab />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /edit awarded entry TEST-SVC-001/i }));
    await user.click(await screen.findByRole("button", { name: /save changes/i }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });

  it("an entry with no stored items opens without crashing", async () => {
    // Every record saved before today has no `items` key at all.
    const legacy = { ...saved } as Partial<AwardedRecord>;
    delete legacy.items;
    mockApis([], [legacy]);
    renderWithQueryClient(<AwardedTab />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /edit awarded entry TEST-SVC-001/i }));
    expect(await screen.findByText(/No line items/i)).toBeInTheDocument();
  });
});

describe("the Edit column does not pollute the list", () => {
  it("is not written into the Excel export", async () => {
    const saved: AwardedRecord = { ...EMPTY_AWARDED, offer_no: "TEST-SVC-001", awarded_value: 1 };
    mockApis([], [saved]);
    renderWithQueryClient(<AwardedTab />);
    // The action column carries no data and is marked exportable:false,
    // so the export helper never sees it. Asserted on the rendered
    // header row: it has no label, which is only safe because it is
    // excluded from the spreadsheet.
    const table = await screen.findByRole("table");
    const headers = within(table).getAllByRole("columnheader").map((h) => h.textContent?.trim());
    expect(headers).toContain("Offer No");
    expect(headers.filter((h) => h === "").length).toBe(1);
  });
});

// ---------------------------------------------------------------------
// Follow-up, 2026-12-14 — Mani's Q-007 screenshot, reviewed after the
// autofill fix above landed.
//
// Q-007 is a quotation with NO line items and NO category, so the
// autofill has nothing to fill "3. Product details" from. What the
// screenshot shows is therefore correct for Type of Product and
// Quantity (empty) and WRONG for Unit, which showed "KG" — a value no
// quotation ever stated. The backend half is pinned by
// tests/test_awarded_edit_and_autofill.py.
// ---------------------------------------------------------------------
describe("Follow-up — the Unit box never invents a value", () => {
  it("has no hard-coded unit in the empty award", () => {
    // The default itself, not its rendering: EMPTY_AWARDED seeds both a
    // fresh form and an edit of a record that predates `items`.
    expect(EMPTY_AWARDED.unit).toBe("");
  });

  it("shows '(not stated)' rather than KG when the quotation states no unit", async () => {
    mockApis([
      offer({
        offer_no: "TEST-NOITEMS-007",
        category: "Product",
        items: [],
        category_stated: false,
      }),
    ]);
    renderWithQueryClient(<AddAwardedTab />);
    await pick("TEST-NOITEMS-007");

    const unit = await screen.findByLabelText("Unit");
    // The bug Mani photographed: this read "KG".
    expect(unit).toHaveValue("");
    expect(within(unit as HTMLSelectElement).getByText("(not stated)")).toBeInTheDocument();
  });

  it("leaves Type of Product and Quantity empty when there is nothing to fill them from", async () => {
    mockApis([offer({ offer_no: "TEST-NOITEMS-007", category: "Product", items: [], category_stated: false })]);
    renderWithQueryClient(<AddAwardedTab />);
    await pick("TEST-NOITEMS-007");

    expect(await screen.findByLabelText("Type of product")).toHaveValue("");
    expect(screen.getByLabelText("Quantity")).toHaveValue("");
  });

  it("fills all three product boxes from line 1 when the quotation does have a line", async () => {
    mockApis([offer({ offer_no: "TEST-PRD-001", category: "Product", items: PRODUCT_ITEMS })]);
    renderWithQueryClient(<AddAwardedTab />);
    await pick("TEST-PRD-001");

    expect(await screen.findByLabelText("Type of product")).toHaveValue("OMEGA 85 5KG");
    expect(screen.getByLabelText("Quantity")).toHaveValue("10");
    expect(screen.getByLabelText("Unit")).toHaveValue("KG");
  });

  it("can display a unit that is not one of the six standard options", async () => {
    // A <select> cannot show a value it has no <option> for: before this
    // the box displayed KG while the form state held "Per Point".
    mockApis([
      offer({
        offer_no: "TEST-ODD-UOM",
        category: "Product",
        items: [{ sn_no: 1, product: "Leak survey", description: "", hsn_sac: "9987", qty: "3", uom: "Per Point", rate: "500", amount: 1500 }],
      }),
    ]);
    renderWithQueryClient(<AddAwardedTab />);
    await pick("TEST-ODD-UOM");

    expect(await screen.findByLabelText("Unit")).toHaveValue("Per Point");
  });
});

describe("Follow-up — a category the quotation never stated is not presented as one", () => {
  it("warns when the source record records no category", async () => {
    mockApis([offer({ offer_no: "TEST-NOITEMS-007", category: "Product", items: [], category_stated: false })]);
    renderWithQueryClient(<AddAwardedTab />);
    await pick("TEST-NOITEMS-007");

    expect(await screen.findByText(/does not record a category/)).toBeInTheDocument();
    expect(screen.getByLabelText("Category")).toHaveValue("Product");
  });

  it("stays silent when the quotation does state one", async () => {
    mockApis([offer({ category_stated: true })]);
    renderWithQueryClient(<AddAwardedTab />);
    await pick("TEST-SVC-001");

    await screen.findByLabelText("Service type for line 1");
    expect(screen.queryByText(/does not record a category/)).not.toBeInTheDocument();
    expect(screen.getByLabelText("Category")).toHaveValue("Service");
  });

  it("stays silent for an older response that carries no flag at all", async () => {
    const { category_stated: _omitted, ...withoutFlag } = offer();
    mockApis([withoutFlag as never]);
    renderWithQueryClient(<AddAwardedTab />);
    await pick("TEST-SVC-001");

    await screen.findByLabelText("Service type for line 1");
    expect(screen.queryByText(/does not record a category/)).not.toBeInTheDocument();
  });
});

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { NewTenderTab } from "@/components/tender/new-tender-tab";
import * as tenderApi from "@/lib/api/tender";
import * as dataEntryApi from "@/lib/api/data-entry";
import * as stockApi from "@/lib/api/stock";
import { EMPTY_DATA_ENTRY_META } from "@/types/data-entry";

// PART 2 — the Tender/Quotation fields from Mani's 21 May 2026 email that
// the API already stored but the form never showed: City, Pincode, State
// Code (auto), Client GSTIN, Contact person, Phone, Email, and the
// Draft/Final/Awarded/Lost/Cancelled status list.

function mockDeps() {
  vi.spyOn(dataEntryApi, "getDataEntryMeta").mockResolvedValue({
    ...EMPTY_DATA_ENTRY_META,
    clients: ["JA Engineering", "Hikal Limited"],
  });
  vi.spyOn(stockApi, "getStockProducts").mockResolvedValue({ products: [] });
  vi.spyOn(tenderApi, "getSavedTenders").mockResolvedValue({ rows: [] });
  vi.spyOn(tenderApi, "getTenderMeta").mockResolvedValue({
    states: ["Karnataka", "Maharashtra", "Tamil Nadu"],
    state_codes: { Karnataka: "29", Maharashtra: "27", "Tamil Nadu": "33" },
    next_offer_no: "PWL/OFF/2026/004",
  });
}

async function fillRequired(user: ReturnType<typeof userEvent.setup>, container: HTMLElement) {
  // ClientCombobox renders a bare <input> with no aria-label; everything
  // this pass added has one, so excluding those finds the combobox.
  const client = container.querySelectorAll(
    'input[type="text"]:not([aria-label]), input:not([type]):not([aria-label])'
  )[0] as HTMLInputElement;
  await user.type(client, "JA Engineering");
  const value = screen.getByLabelText("Tender value");
  await user.clear(value);
  await user.type(value, "50000");
}

/** Waits until the fetched dropdown data has actually arrived. Waiting on
 *  the State code showing "29" is NOT a valid gate — emptyTender seeds
 *  that value, so it is already there before the query resolves. */
async function waitForMeta() {
  await screen.findByRole("option", { name: "Tamil Nadu" });
}

beforeEach(mockDeps);
afterEach(() => {
  vi.restoreAllMocks();
});

describe("NewTenderTab — the fields Mani asked for", () => {
  it("shows City, Pincode, GSTIN, Contact person, Phone and Email", async () => {
    renderWithQueryClient(<NewTenderTab />);
    for (const label of ["City", "Pincode", "Client GSTIN", "Contact person", "Phone", "Email"]) {
      expect(await screen.findByLabelText(label), label).toBeInTheDocument();
    }
  });

  it("sends every one of them on save", async () => {
    const save = vi.spyOn(tenderApi, "saveTender").mockResolvedValue({ status: "ok" });
    const { container } = renderWithQueryClient(<NewTenderTab />);
    await screen.findByLabelText("City");
    const user = userEvent.setup();

    await fillRequired(user, container);
    await user.type(screen.getByLabelText("City"), "Bengaluru");
    await user.type(screen.getByLabelText("Pincode"), "560058");
    await user.type(screen.getByLabelText("Client GSTIN"), "29AADCP6488R1Z9");
    await user.type(screen.getByLabelText("Contact person"), "Mr Buyer");
    await user.type(screen.getByLabelText("Phone"), "9876543210");
    await user.type(screen.getByLabelText("Email"), "buyer@example.com");
    await user.type(screen.getByLabelText("Other details"), "discussed on call");
    await user.click(screen.getByText("Save Tender"));

    await waitFor(() =>
      expect(save.mock.calls[0][0]).toMatchObject({
        city: "Bengaluru",
        pincode: "560058",
        client_gstin: "29AADCP6488R1Z9",
        contact_person: "Mr Buyer",
        phone: "9876543210",
        email: "buyer@example.com",
        other_details: "discussed on call",
      })
    );
  });

  it("Client Name is an autocomplete over previous clients", async () => {
    const { container } = renderWithQueryClient(<NewTenderTab />);
    await screen.findByLabelText("City");

    const client = container.querySelectorAll(
      'input[type="text"]:not([aria-label]), input:not([type]):not([aria-label])'
    )[0] as HTMLInputElement;
    const listId = client.getAttribute("list");
    expect(listId).toBe("tender-clients");
    // The suggestions really are the previous clients, not a static list.
    await waitFor(() => {
      const options = Array.from(container.querySelectorAll(`#${listId} option`)).map((o) => o.getAttribute("value"));
      expect(options).toEqual(["JA Engineering", "Hikal Limited"]);
    });
  });
});

describe("NewTenderTab — State Code is automatic", () => {
  it("fills from the default state and stays read-only", async () => {
    renderWithQueryClient(<NewTenderTab />);
    await waitForMeta();
    expect(screen.getByLabelText("State code")).toHaveValue("29");
    expect(screen.getByLabelText("State code")).toHaveAttribute("readonly");
  });

  it("follows the state when it changes", async () => {
    renderWithQueryClient(<NewTenderTab />);
    await waitForMeta();

    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("State"), "Tamil Nadu");
    await waitFor(() => expect(screen.getByLabelText("State code")).toHaveValue("33"));

    await user.selectOptions(screen.getByLabelText("State"), "Maharashtra");
    await waitFor(() => expect(screen.getByLabelText("State code")).toHaveValue("27"));
  });

  it("is sent with the save, derived rather than typed", async () => {
    const save = vi.spyOn(tenderApi, "saveTender").mockResolvedValue({ status: "ok" });
    const { container } = renderWithQueryClient(<NewTenderTab />);
    await waitForMeta();
    const user = userEvent.setup();

    await fillRequired(user, container);
    await user.selectOptions(screen.getByLabelText("State"), "Maharashtra");
    await user.click(screen.getByText("Save Tender"));

    await waitFor(() => expect(save.mock.calls[0][0]).toMatchObject({ state: "Maharashtra", state_code: "27" }));
  });
});

describe("NewTenderTab — status vocabulary", () => {
  it("offers Mani's five statuses, not the old Pending/Won wording", async () => {
    renderWithQueryClient(<NewTenderTab />);
    const select = await screen.findByLabelText("Status");
    expect(Array.from(select.querySelectorAll("option")).map((o) => o.textContent)).toEqual([
      "Draft", "Final", "Awarded", "Lost", "Cancelled",
    ]);
  });

  it("records the date when the status is changed", async () => {
    const save = vi.spyOn(tenderApi, "saveTender").mockResolvedValue({ status: "ok" });
    const { container } = renderWithQueryClient(<NewTenderTab />);
    await screen.findByLabelText("Status");
    const user = userEvent.setup();

    await fillRequired(user, container);
    await user.selectOptions(screen.getByLabelText("Status"), "Lost");
    await user.click(screen.getByText("Save Tender"));

    await waitFor(() => {
      const sent = save.mock.calls[0][0] as Record<string, unknown>;
      expect(sent.status).toBe("Lost");
      expect(sent.status_date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    });
  });
});

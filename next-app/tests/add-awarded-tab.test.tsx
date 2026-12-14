import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { AddAwardedTab } from "@/components/tender/add-awarded-tab";
import { useAuthStore } from "@/stores/auth-store";
import * as tenderApi from "@/lib/api/tender";
import type { OfferOption } from "@/lib/api/tender";

// Mani's 21 May email, Awarded module. The old AddAwardedTab could only
// pick from a truncated native <select> of tenders, had no Product fields
// at all, never filled State, had no "View quotation" link, and happily
// awarded the same offer twice (overwriting the first entry silently).

function offer(over: Partial<OfferOption> = {}): OfferOption {
  return {
    offer_no: "Q-360/12/2026",
    source: "quotation",
    client_name: "JA Engineering",
    address: "Peenya Industrial Area",
    city: "Bengaluru",
    state: "Maharashtra",
    gstin: "",
    date: "2026-12-01",
    value: 118000,
    category: "Product",
    status: "Final",
    owner_role: "desk2",
    already_awarded: false,
    // Awarded-autofill bug, 2026-12-14 — every option now carries its
    // quotation's line items (an empty array when it has none).
    items: [],
    ...over,
  };
}

function mockApis(options: OfferOption[], awardedRows: unknown[] = []) {
  vi.spyOn(tenderApi, "getTenderMeta").mockResolvedValue({
    states: ["Karnataka", "Maharashtra", "Tamil Nadu"],
    state_codes: { Karnataka: "29", Maharashtra: "27", "Tamil Nadu": "33" },
    next_offer_no: "PWL/OFF/2026/004",
  });
  vi.spyOn(tenderApi, "getOfferOptions").mockResolvedValue({ options });
  vi.spyOn(tenderApi, "getAwardedTenders").mockResolvedValue({ rows: awardedRows as never });
}

function mockSave(result: Partial<tenderApi.SaveAwardedResult> = {}) {
  return vi.spyOn(tenderApi, "saveAwardedTender").mockResolvedValue({
    status: "ok",
    offer_no: "Q-360/12/2026",
    replaced: false,
    linked_status_updated: ["quotation"],
    ...result,
  });
}

async function pickFirstOffer(label = "Q-360/12/2026") {
  const user = userEvent.setup();
  const button = await screen.findByRole("button", { name: new RegExp(label.replace(/[/\\^$*+?.()|[\]{}]/g, "\\$&")) });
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

describe("AddAwardedTab — picking an offer", () => {
  it("lists each offer with number, client, date and value", async () => {
    mockApis([offer()]);
    renderWithQueryClient(<AddAwardedTab />);

    const row = await screen.findByRole("button", { name: /Q-360\/12\/2026/ });
    expect(row).toHaveTextContent("JA Engineering");
    expect(row).toHaveTextContent("2026-12-01");
    expect(row).toHaveTextContent("1,18,000");
  });

  it("filters the list by the search box", async () => {
    mockApis([offer(), offer({ offer_no: "Q-359/11/2026", client_name: "Hikal Limited" })]);
    renderWithQueryClient(<AddAwardedTab />);
    await screen.findByRole("button", { name: /Q-360/ });

    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Search quotations and tenders"), "Hikal");

    expect(screen.queryByRole("button", { name: /Q-360/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Q-359/ })).toBeInTheDocument();
  });

  it("auto-fills client, address, state and state code from the picked quotation", async () => {
    mockApis([offer()]);
    renderWithQueryClient(<AddAwardedTab />);
    await pickFirstOffer();

    expect(screen.getByLabelText("Client name")).toHaveValue("JA Engineering");
    expect(screen.getByLabelText("Offer number")).toHaveValue("Q-360/12/2026");
    expect(screen.getByLabelText("Awarded value")).toHaveValue(118000);
    // State was never filled by the old form at all.
    await waitFor(() => expect(screen.getByLabelText("State code")).toHaveValue("27"));
  });

  it("state code is read-only so it cannot drift from the state", async () => {
    mockApis([offer()]);
    renderWithQueryClient(<AddAwardedTab />);
    await pickFirstOffer();
    expect(screen.getByLabelText("State code")).toHaveAttribute("readonly");
  });

  it("shows a View quotation link for a quotation-sourced offer", async () => {
    mockApis([offer()]);
    renderWithQueryClient(<AddAwardedTab />);
    await pickFirstOffer();

    const link = screen.getByRole("link", { name: /View quotation/ });
    expect(link).toHaveAttribute("href", "/quotations?quote=Q-360%2F12%2F2026");
  });

  it("shows a View tender link for a tender-sourced offer", async () => {
    mockApis([offer({ offer_no: "PWL/OFF/2026/001", source: "tender" })]);
    renderWithQueryClient(<AddAwardedTab />);
    await pickFirstOffer("PWL/OFF/2026/001");
    expect(screen.getByRole("link", { name: /View tender/ })).toHaveAttribute("href", "/tender");
  });

  it("says so plainly when there is nothing to pick", async () => {
    mockApis([]);
    renderWithQueryClient(<AddAwardedTab />);
    expect(await screen.findByText(/No quotations or tenders found yet/)).toBeInTheDocument();
  });
});

describe("AddAwardedTab — Product vs Service fields", () => {
  it("a Product offer shows product fields and no audit fields", async () => {
    mockApis([offer({ category: "Product" })]);
    renderWithQueryClient(<AddAwardedTab />);
    await pickFirstOffer();

    expect(screen.getByLabelText("Type of product")).toBeInTheDocument();
    expect(screen.getByLabelText("Quantity")).toBeInTheDocument();
    expect(screen.getByLabelText("Unit")).toBeInTheDocument();
    expect(screen.getByLabelText("Delivery date")).toBeInTheDocument();
    expect(screen.queryByLabelText("Type of audit")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Validity from")).not.toBeInTheDocument();
  });

  it("the category is auto-selected from the quotation", async () => {
    mockApis([offer({ category: "Service" })]);
    renderWithQueryClient(<AddAwardedTab />);
    await pickFirstOffer();

    expect(screen.getByLabelText("Type of audit")).toBeInTheDocument();
    expect(screen.getByLabelText("Validity from")).toBeInTheDocument();
    expect(screen.getByLabelText("Validity to")).toBeInTheDocument();
    expect(screen.getByLabelText("Number of audits")).toBeInTheDocument();
    expect(screen.queryByLabelText("Type of product")).not.toBeInTheDocument();
  });

  it("the category stays changeable after auto-selection", async () => {
    mockApis([offer({ category: "Product" })]);
    renderWithQueryClient(<AddAwardedTab />);
    const user = await pickFirstOffer();

    await user.selectOptions(screen.getByLabelText("Category"), "Service");
    expect(screen.getByLabelText("Type of audit")).toBeInTheDocument();
    expect(screen.queryByLabelText("Type of product")).not.toBeInTheDocument();
  });
});

describe("AddAwardedTab — validation in plain English", () => {
  it("refuses to save with no offer picked", async () => {
    mockApis([offer()]);
    const save = mockSave();
    renderWithQueryClient(<AddAwardedTab />);
    await screen.findByRole("button", { name: /Q-360/ });

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Save Awarded Entry" }));

    expect(await screen.findByText(/pick an offer number first/)).toBeInTheDocument();
    expect(save).not.toHaveBeenCalled();
  });

  it("requires an awarded value", async () => {
    mockApis([offer({ value: 0 })]);
    const save = mockSave();
    renderWithQueryClient(<AddAwardedTab />);
    const user = await pickFirstOffer();

    await user.click(screen.getByRole("button", { name: "Save Awarded Entry" }));
    expect(await screen.findByText(/Awarded value is required/)).toBeInTheDocument();
    expect(save).not.toHaveBeenCalled();
  });

  it("requires a client name", async () => {
    mockApis([offer({ client_name: "" })]);
    const save = mockSave();
    renderWithQueryClient(<AddAwardedTab />);
    const user = await pickFirstOffer();

    await user.click(screen.getByRole("button", { name: "Save Awarded Entry" }));
    expect(await screen.findByText(/Client name is required/)).toBeInTheDocument();
    expect(save).not.toHaveBeenCalled();
  });
});

describe("AddAwardedTab — saving and the quotation link", () => {
  it("reports which linked record was marked Awarded", async () => {
    mockApis([offer()]);
    mockSave({ linked_status_updated: ["quotation"] });
    renderWithQueryClient(<AddAwardedTab />);
    const user = await pickFirstOffer();

    await user.click(screen.getByRole("button", { name: "Save Awarded Entry" }));
    expect(await screen.findByText(/linked quotation is now marked Awarded/)).toBeInTheDocument();
  });

  it("warns instead of claiming a link when the number matched nothing", async () => {
    mockApis([offer()]);
    mockSave({ linked_status_updated: [] });
    renderWithQueryClient(<AddAwardedTab />);
    const user = await pickFirstOffer();

    await user.click(screen.getByRole("button", { name: "Save Awarded Entry" }));
    const note = await screen.findByText(/no matching quotation or tender was found/);
    expect(note).toBeInTheDocument();
    // Saved, so not an error — a warning.
    expect(note).not.toHaveAttribute("role", "alert");
  });

  it("sends the product fields on a Product award", async () => {
    mockApis([offer({ category: "Product" })]);
    const save = mockSave();
    renderWithQueryClient(<AddAwardedTab />);
    const user = await pickFirstOffer();

    await user.type(screen.getByLabelText("Type of product"), "OMEGA 51");
    await user.type(screen.getByLabelText("Quantity"), "200");
    await user.click(screen.getByRole("button", { name: "Save Awarded Entry" }));

    expect(save.mock.calls[0][0]).toMatchObject({
      offer_no: "Q-360/12/2026",
      category: "Product",
      product_type: "OMEGA 51",
      quantity: "200",
    });
  });

  it("sends validity from/to on a Service award", async () => {
    mockApis([offer({ category: "Service" })]);
    const save = mockSave();
    renderWithQueryClient(<AddAwardedTab />);
    const user = await pickFirstOffer();

    await user.type(screen.getByLabelText("Validity from"), "2027-01-01");
    await user.type(screen.getByLabelText("Validity to"), "2027-12-31");
    await user.type(screen.getByLabelText("Type of audit"), "Energy Audit");
    await user.click(screen.getByRole("button", { name: "Save Awarded Entry" }));

    expect(save.mock.calls[0][0]).toMatchObject({
      validity_from: "2027-01-01",
      validity_to: "2027-12-31",
      type_of_audit: "Energy Audit",
    });
  });

  it("shows the server's duplicate-award message", async () => {
    mockApis([offer()]);
    const { ApiError } = await import("@/lib/api/client");
    vi.spyOn(tenderApi, "saveAwardedTender").mockRejectedValue(
      new ApiError(409, { detail: "Offer number Q-360/12/2026 is already awarded (P.O. PO-1, value 500). Only MD can replace an existing awarded entry." })
    );
    renderWithQueryClient(<AddAwardedTab />);
    const user = await pickFirstOffer();

    await user.click(screen.getByRole("button", { name: "Save Awarded Entry" }));
    expect(await screen.findByText(/already awarded/)).toBeInTheDocument();
  });
});

describe("AddAwardedTab — one award per quotation", () => {
  it("warns a desk user up front and offers no replace button", async () => {
    mockApis([offer({ already_awarded: true })]);
    renderWithQueryClient(<AddAwardedTab />);
    await pickFirstOffer();

    expect(screen.getByText(/already has an awarded entry/)).toBeInTheDocument();
    expect(screen.getByText(/Only MD can replace/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Replace existing entry/ })).not.toBeInTheDocument();
  });

  it("gives md a Replace button that confirms the replacement", async () => {
    useAuthStore.getState().setSession("t", { username: "priyanshu", role: "md", name: "Priyanshu" });
    mockApis([offer({ already_awarded: true })]);
    const save = mockSave({ replaced: true });
    renderWithQueryClient(<AddAwardedTab />);
    const user = await pickFirstOffer();

    await user.click(screen.getByRole("button", { name: /Replace existing entry/ }));

    expect(save.mock.calls[0][0].confirm_replace).toBe(true);
    expect(await screen.findByText(/Awarded entry replaced/)).toBeInTheDocument();
  });

  it("an ordinary save never sets confirm_replace", async () => {
    mockApis([offer()]);
    const save = mockSave();
    renderWithQueryClient(<AddAwardedTab />);
    const user = await pickFirstOffer();

    await user.click(screen.getByRole("button", { name: "Save Awarded Entry" }));
    expect(save.mock.calls[0][0].confirm_replace).toBe(false);
  });
});

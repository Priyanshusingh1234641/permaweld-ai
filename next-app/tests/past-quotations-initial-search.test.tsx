import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { PastQuotationsTab } from "@/components/quotation/past-quotations-tab";
import * as quotationApi from "@/lib/api/quotation";
import type { QuotationHistoryEntry } from "@/types/quotation";

// Phase 72 — OPEN_QUOTATION ui_action support. "Quotation Q-22 kholo"
// should land here with Q-22 already filtered to the top, not a blank
// search box the user has to retype into.

function makeQuotes(): QuotationHistoryEntry[] {
  return [
    { quote_no: "Q-22", date: "2026-06-11", client: "Demo Customer 20-Unit 2", grand_total: 21240, saved_by: "desk1" } as QuotationHistoryEntry,
    { quote_no: "Q-23", date: "2026-06-12", client: "Demo Customer 41", grand_total: 50000, saved_by: "desk1" } as QuotationHistoryEntry,
  ];
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("PastQuotationsTab initialSearch (Phase 72)", () => {
  it("pre-filters to the referenced quotation when initialSearch is provided", async () => {
    vi.spyOn(quotationApi, "getQuotationHistory").mockResolvedValue({ quotes: makeQuotes() });
    renderWithQueryClient(<PastQuotationsTab onEdit={() => {}} role="md" initialSearch="Q-22" />);

    expect(await screen.findByText(/Demo Customer 20-Unit 2/)).toBeInTheDocument();
    expect(screen.queryByText(/Demo Customer 41/)).not.toBeInTheDocument();
    expect(screen.getByPlaceholderText("Search quotes…")).toHaveValue("Q-22");
  });

  it("shows every quotation (the existing, unchanged default) when initialSearch is omitted", async () => {
    vi.spyOn(quotationApi, "getQuotationHistory").mockResolvedValue({ quotes: makeQuotes() });
    renderWithQueryClient(<PastQuotationsTab onEdit={() => {}} role="md" />);

    expect(await screen.findByText(/Demo Customer 20-Unit 2/)).toBeInTheDocument();
    expect(screen.getByText(/Demo Customer 41/)).toBeInTheDocument();
  });

  it("the user can still change the pre-filled search — never locked", async () => {
    vi.spyOn(quotationApi, "getQuotationHistory").mockResolvedValue({ quotes: makeQuotes() });
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();

    renderWithQueryClient(<PastQuotationsTab onEdit={() => {}} role="md" initialSearch="Q-22" />);
    await screen.findByText(/Demo Customer 20-Unit 2/);

    const input = screen.getByPlaceholderText("Search quotes…");
    await user.clear(input);
    await user.type(input, "Demo Customer 41");

    expect(await screen.findByText(/Demo Customer 41/)).toBeInTheDocument();
    expect(screen.queryByText(/Demo Customer 20-Unit 2/)).not.toBeInTheDocument();
  });
});

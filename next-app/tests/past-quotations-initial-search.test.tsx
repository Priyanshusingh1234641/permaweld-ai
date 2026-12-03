import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { PastQuotationsTab } from "@/components/quotation/past-quotations-tab";
import * as quotationApi from "@/lib/api/quotation";
import * as tenderApi from "@/lib/api/tender";
import type { QuotationHistoryEntry } from "@/types/quotation";

// Phase 72 — OPEN_QUOTATION ui_action support. "Quotation Q-22 kholo"
// should land here with Q-22 already filtered to the top, not a blank
// search box the user has to retype into.
//
// Updated 2026-12-03 for PART 5: the list is now the shared RecordList,
// so its search box is found by its label. This test caught a real
// regression during that rework — initialSearch had been repurposed to
// only select a row, which lost the pre-filtering Phase 72 exists for.

/** The client name now appears in BOTH a table cell and the "Filter by
 *  client" dropdown, so every row assertion is scoped to the table body. */
function bodyText(): string {
  return document.querySelector("tbody")?.textContent ?? "";
}

function mockChain() {
  // The selection panel fetches the linked-records chain.
  vi.spyOn(tenderApi, "getRecordChain").mockResolvedValue({
    offer_no: "", quotation: null, awarded: null, invoices: [],
    invoice_total: 0, is_awarded: false, invoice_count: 0,
  });
}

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
    mockChain();
    renderWithQueryClient(<PastQuotationsTab onEdit={() => {}} role="md" initialSearch="Q-22" />);

    await screen.findByText("Q-22");
    expect(bodyText()).toContain("Demo Customer 20-Unit 2");
    expect(bodyText()).not.toContain("Demo Customer 41");
    expect(screen.getByLabelText("Search quotations")).toHaveValue("Q-22");
  });

  it("shows every quotation (the existing, unchanged default) when initialSearch is omitted", async () => {
    vi.spyOn(quotationApi, "getQuotationHistory").mockResolvedValue({ quotes: makeQuotes() });
    mockChain();
    renderWithQueryClient(<PastQuotationsTab onEdit={() => {}} role="md" />);

    await screen.findByText("Q-22");
    expect(bodyText()).toContain("Demo Customer 20-Unit 2");
    expect(bodyText()).toContain("Demo Customer 41");
  });

  it("the user can still change the pre-filled search — never locked", async () => {
    vi.spyOn(quotationApi, "getQuotationHistory").mockResolvedValue({ quotes: makeQuotes() });
    mockChain();
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();

    renderWithQueryClient(<PastQuotationsTab onEdit={() => {}} role="md" initialSearch="Q-22" />);
    await screen.findByText("Q-22");

    const input = screen.getByLabelText("Search quotations");
    await user.clear(input);
    await user.type(input, "Demo Customer 41");

    await waitFor(() => {
      expect(bodyText()).toContain("Demo Customer 41");
      expect(bodyText()).not.toContain("Demo Customer 20-Unit 2");
    });
  });
});

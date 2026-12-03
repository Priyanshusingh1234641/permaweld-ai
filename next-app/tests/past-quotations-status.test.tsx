import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { PastQuotationsTab } from "@/components/quotation/past-quotations-tab";
import * as quotationApi from "@/lib/api/quotation";
import * as tenderApi from "@/lib/api/tender";
import type { QuotationHistoryEntry } from "@/types/quotation";

// Regression tests for the 2026-12-02 quotation save/edit rework's Past
// Quotations UI requirements: a visible Draft/Final status, a "Last
// edited by" line, and Download hidden for drafts (there is no PDF to
// download yet — the backend 404s that case with an explicit message).
//
// Updated 2026-12-03 for PART 5: Past Quotations is now the shared
// RecordList (search, filters, sort, pagination, Excel export), so the
// status is a table column and Edit/Download/Delete live in the panel
// that opens when a row is selected. The guarantees are unchanged.

function makeQuotes(): QuotationHistoryEntry[] {
  return [
    {
      quote_no: "Q-170/11/2026", date: "2026-11-20", client: "Final Co", grand_total: 1180,
      saved_by: "desk1", status: "final", last_edited_by: "desk1 (desk1)", updated_at: "2026-11-21 09:00",
    },
    {
      quote_no: "Q-180/11/2026", date: "2026-11-22", client: "Draft Co", grand_total: 500,
      saved_by: "desk1", status: "draft", last_edited_by: "desk1 (desk1)", created_at: "2026-11-22 10:00",
    },
  ];
}

function mockDeps(quotes = makeQuotes()) {
  vi.spyOn(quotationApi, "getQuotationHistory").mockResolvedValue({ quotes });
  // The selection panel renders LinkedRecordsPanel, which fetches the chain.
  vi.spyOn(tenderApi, "getRecordChain").mockResolvedValue({
    offer_no: "", quotation: null, awarded: null, invoices: [],
    invoice_total: 0, is_awarded: false, invoice_count: 0,
  });
}

/** Clicks the table row for this quote_no and returns the panel below. */
async function openRow(quoteNo: string): Promise<HTMLElement> {
  const user = userEvent.setup();
  const body = document.querySelector("tbody")!;
  await user.click(within(body).getByText(quoteNo));
  // The panel is the box holding the row actions.
  const edit = await screen.findByRole("button", { name: "Edit" });
  return edit.closest("div.rounded-\\[var\\(--radius-control\\)\\]")?.parentElement ?? edit.parentElement!;
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("PastQuotationsTab — Draft/Final status", () => {
  it("shows the status as a column for every quotation", async () => {
    mockDeps();
    renderWithQueryClient(<PastQuotationsTab onEdit={() => {}} role="md" />);
    await screen.findByText("Q-170/11/2026");

    const body = document.querySelector("tbody")!;
    expect(within(body).getByText("final")).toBeInTheDocument();
    expect(within(body).getByText("draft")).toBeInTheDocument();
  });

  it("offers Download for a generated quotation", async () => {
    mockDeps();
    renderWithQueryClient(<PastQuotationsTab onEdit={() => {}} role="md" />);
    await screen.findByText("Q-170/11/2026");

    await openRow("Q-170/11/2026");
    expect(screen.getByRole("button", { name: "Download PDF" })).toBeInTheDocument();
  });

  it("hides Download for a draft — no PDF exists yet", async () => {
    mockDeps();
    renderWithQueryClient(<PastQuotationsTab onEdit={() => {}} role="md" />);
    await screen.findByText("Q-180/11/2026");

    await openRow("Q-180/11/2026");
    expect(screen.queryByRole("button", { name: "Download PDF" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Edit" })).toBeInTheDocument();
  });

  it("shows who last edited it and when", async () => {
    mockDeps();
    renderWithQueryClient(<PastQuotationsTab onEdit={() => {}} role="md" />);
    await screen.findByText("Q-170/11/2026");

    await openRow("Q-170/11/2026");
    expect(screen.getByText(/Last edited by desk1 \(desk1\) on 2026-11-21 09:00/)).toBeInTheDocument();
  });

  it("Edit works for a draft just like a final quotation — opens it with the real quote_no", async () => {
    mockDeps();
    const onEdit = vi.fn();
    renderWithQueryClient(<PastQuotationsTab onEdit={onEdit} role="md" />);
    await screen.findByText("Q-180/11/2026");

    await openRow("Q-180/11/2026");
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Edit" }));

    expect(onEdit).toHaveBeenCalledWith(expect.objectContaining({ quote_no: "Q-180/11/2026" }));
  });

  it("a desk only sees its own quotations, md sees all", async () => {
    mockDeps([
      ...makeQuotes(),
      { quote_no: "Q-900/11/2026", date: "2026-11-25", client: "Other Desk Co", grand_total: 1, saved_by: "desk2" },
    ]);
    const { unmount } = renderWithQueryClient(<PastQuotationsTab onEdit={() => {}} role="desk1" />);
    await screen.findByText("Q-170/11/2026");
    expect(screen.queryByText("Q-900/11/2026")).not.toBeInTheDocument();
    unmount();

    renderWithQueryClient(<PastQuotationsTab onEdit={() => {}} role="md" />);
    expect(await screen.findByText("Q-900/11/2026")).toBeInTheDocument();
  });
});

import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { PastQuotationsTab } from "@/components/quotation/past-quotations-tab";
import * as quotationApi from "@/lib/api/quotation";
import type { QuotationHistoryEntry } from "@/types/quotation";

// Regression tests for the 2026-12-02 quotation save/edit rework's Past
// Quotations UI requirements: a visible Draft/Final status, a "Last
// edited by" line, and Download hidden for drafts (there is no PDF to
// download yet — the backend 404s that case with an explicit message).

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

// Each quotation renders as a sibling <div> under ".space-y-2" — the
// client name is its own bare JSX text node (split from the surrounding
// " — " literals), so exact-text queries can't find it; locating the
// row by its (always-unique) quote_no substring instead.
function findRow(container: HTMLElement, quoteNo: string): HTMLElement {
  const rows = Array.from(container.querySelectorAll(".space-y-2 > div")) as HTMLElement[];
  const row = rows.find((r) => r.textContent?.includes(quoteNo));
  if (!row) throw new Error(`No row found for ${quoteNo}`);
  return row;
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("PastQuotationsTab — Draft/Final status", () => {
  it("shows a Final badge and a Download button for a generated quotation", async () => {
    vi.spyOn(quotationApi, "getQuotationHistory").mockResolvedValue({ quotes: makeQuotes() });
    const { container } = renderWithQueryClient(<PastQuotationsTab onEdit={() => {}} role="md" />);

    await screen.findByText(/Q-170\/11\/2026/);
    const finalRow = findRow(container, "Q-170/11/2026");
    expect(finalRow.textContent).toContain("Final");
    expect(within(finalRow).getByRole("button", { name: "Download" })).toBeInTheDocument();
  });

  it("shows a Draft badge and hides Download (no PDF exists yet)", async () => {
    vi.spyOn(quotationApi, "getQuotationHistory").mockResolvedValue({ quotes: makeQuotes() });
    const { container } = renderWithQueryClient(<PastQuotationsTab onEdit={() => {}} role="md" />);

    await screen.findByText(/Q-180\/11\/2026/);
    const draftRow = findRow(container, "Q-180/11/2026");
    expect(draftRow.textContent).toContain("Draft");
    expect(within(draftRow).queryByRole("button", { name: "Download" })).not.toBeInTheDocument();
    expect(within(draftRow).getByRole("button", { name: "Edit" })).toBeInTheDocument();
  });

  it("shows who last edited it and when", async () => {
    vi.spyOn(quotationApi, "getQuotationHistory").mockResolvedValue({ quotes: makeQuotes() });
    renderWithQueryClient(<PastQuotationsTab onEdit={() => {}} role="md" />);

    expect(await screen.findByText(/Last edited by desk1 \(desk1\) on 2026-11-21 09:00/)).toBeInTheDocument();
    expect(await screen.findByText(/Last edited by desk1 \(desk1\) on 2026-11-22 10:00/)).toBeInTheDocument();
  });

  it("Edit works for a draft just like a final quotation — opens it with the real quote_no", async () => {
    vi.spyOn(quotationApi, "getQuotationHistory").mockResolvedValue({ quotes: makeQuotes() });
    const onEdit = vi.fn();
    const { container } = renderWithQueryClient(<PastQuotationsTab onEdit={onEdit} role="md" />);
    await screen.findByText(/Q-180\/11\/2026/);

    const user = userEvent.setup();
    const draftRow = findRow(container, "Q-180/11/2026");
    await user.click(within(draftRow).getByRole("button", { name: "Edit" }));

    expect(onEdit).toHaveBeenCalledWith(expect.objectContaining({ quote_no: "Q-180/11/2026" }));
  });
});

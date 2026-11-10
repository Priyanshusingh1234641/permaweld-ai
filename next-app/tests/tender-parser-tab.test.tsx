import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { TenderParserTab } from "@/components/tender/tender-parser-tab";
import * as api from "@/lib/api/tender-parser";
import type { TenderDraft } from "@/types/tender-parser";

// MASTER TASK v4, Phase 4 — Tender Parser. Nothing here is ever saved
// to the real tender module directly — approving goes through the
// mocked API only.

function makeDraft(overrides: Partial<TenderDraft> = {}): TenderDraft {
  return {
    draft_id: "tender-1",
    status: "draft",
    created_at: "2026-11-10T08:00:00Z",
    created_by: "desk2",
    source_filename: "tender.pdf",
    extraction: {
      tender_no: { value: "GEM/2026/B/1001", confidence: "high" },
      buyer: { value: "Indian Railways", confidence: "high" },
      emd_amount: { value: 50000, confidence: "medium" },
      bid_end_date: { value: "2026-11-20", confidence: "high" },
      pre_bid_date: { value: null, confidence: "low" },
      opening_date: { value: "2026-11-21", confidence: "high" },
      eligibility_notes: { value: "MSME registered vendors preferred", confidence: "medium" },
      boq_items: [{ description: "Industrial lubricant supply", qty: 500, unit: "KG", confidence: "high" }],
    },
    decided_at: null,
    decided_by: null,
    saved_offer_no: null,
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("TenderParserTab", () => {
  it("shows an empty state when there are no pending drafts", async () => {
    vi.spyOn(api, "getTenderDrafts").mockResolvedValue({ drafts: [] });
    vi.spyOn(api, "getUpcomingTenderDeadlines").mockResolvedValue({ upcoming: [] });
    renderWithQueryClient(<TenderParserTab />);
    expect(await screen.findByText("No pending tender drafts")).toBeInTheDocument();
  });

  it("parsing a PDF calls the API", async () => {
    vi.spyOn(api, "getTenderDrafts").mockResolvedValue({ drafts: [] });
    vi.spyOn(api, "getUpcomingTenderDeadlines").mockResolvedValue({ upcoming: [] });
    const parseSpy = vi.spyOn(api, "parseTenderPdf").mockResolvedValue(makeDraft());

    renderWithQueryClient(<TenderParserTab />);
    const user = userEvent.setup();
    const file = new File(["fake pdf"], "tender.pdf", { type: "application/pdf" });
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(input, file);
    await user.click(screen.getByRole("button", { name: "Parse" }));

    await waitFor(() => expect(parseSpy).toHaveBeenCalled());
    expect(parseSpy.mock.calls[0][0]).toBe(file);
  });

  it("shows extracted fields with confidence badges and BOQ items", async () => {
    vi.spyOn(api, "getTenderDrafts").mockResolvedValue({ drafts: [makeDraft()] });
    vi.spyOn(api, "getUpcomingTenderDeadlines").mockResolvedValue({ upcoming: [] });
    renderWithQueryClient(<TenderParserTab />);

    expect(await screen.findByDisplayValue("GEM/2026/B/1001")).toBeInTheDocument();
    expect(screen.getByDisplayValue("Indian Railways")).toBeInTheDocument();
    expect(screen.getAllByText("medium confidence").length).toBeGreaterThan(0); // emd_amount + eligibility_notes
    expect(screen.getByText("Industrial lubricant supply")).toBeInTheDocument();
    expect(screen.getByText("MSME registered vendors preferred")).toBeInTheDocument();
  });

  it("shows upcoming deadlines when present", async () => {
    vi.spyOn(api, "getTenderDrafts").mockResolvedValue({ drafts: [] });
    vi.spyOn(api, "getUpcomingTenderDeadlines").mockResolvedValue({
      upcoming: [
        { draft_id: "tender-1", tender_no: "GEM/2026/B/1001", buyer: "Indian Railways", deadline_type: "bid_end_date", deadline_label: "bid submission deadline", deadline_date: "2026-11-12", days_remaining: 2 },
      ],
    });
    renderWithQueryClient(<TenderParserTab />);

    expect(await screen.findByText(/GEM\/2026\/B\/1001/)).toBeInTheDocument();
    expect(screen.getByText("in 2 day(s)")).toBeInTheDocument();
  });

  it("confirming calls approve with the pre-filled, human-editable entry", async () => {
    vi.spyOn(api, "getTenderDrafts").mockResolvedValue({ drafts: [makeDraft()] });
    vi.spyOn(api, "getUpcomingTenderDeadlines").mockResolvedValue({ upcoming: [] });
    const approveSpy = vi.spyOn(api, "approveTenderDraft").mockResolvedValue(makeDraft({ status: "approved", saved_offer_no: "GEM/2026/B/1001" }));

    renderWithQueryClient(<TenderParserTab />);
    const user = userEvent.setup();
    await screen.findByDisplayValue("GEM/2026/B/1001");
    await user.click(screen.getByRole("button", { name: /Confirm & save to Tender module/ }));

    await waitFor(() => expect(approveSpy).toHaveBeenCalled());
    expect(approveSpy.mock.calls[0][0]).toBe("tender-1");
    expect(approveSpy.mock.calls[0][1]).toMatchObject({ offer_no: "GEM/2026/B/1001", client_name: "Indian Railways" });
  });

  it("rejecting calls the reject API", async () => {
    vi.spyOn(api, "getTenderDrafts").mockResolvedValue({ drafts: [makeDraft()] });
    vi.spyOn(api, "getUpcomingTenderDeadlines").mockResolvedValue({ upcoming: [] });
    const rejectSpy = vi.spyOn(api, "rejectTenderDraft").mockResolvedValue(makeDraft({ status: "rejected" }));

    renderWithQueryClient(<TenderParserTab />);
    const user = userEvent.setup();
    await screen.findByDisplayValue("GEM/2026/B/1001");
    await user.click(screen.getByRole("button", { name: "Reject" }));

    await waitFor(() => expect(rejectSpy).toHaveBeenCalled());
    expect(rejectSpy.mock.calls[0][0]).toBe("tender-1");
  });

  it("shows the saved offer number for an approved draft, never an editable form again", async () => {
    vi.spyOn(api, "getTenderDrafts").mockResolvedValue({ drafts: [makeDraft({ status: "approved", saved_offer_no: "GEM/2026/B/1001" })] });
    vi.spyOn(api, "getUpcomingTenderDeadlines").mockResolvedValue({ upcoming: [] });
    renderWithQueryClient(<TenderParserTab />);

    expect(await screen.findByText("Saved — GEM/2026/B/1001")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Confirm & save/ })).not.toBeInTheDocument();
  });
});

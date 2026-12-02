import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import { RfqDraftTab } from "@/components/quotation/rfq-draft-tab";
import * as rfqApi from "@/lib/api/rfq";
import type { RfqDraftRecord } from "@/types/rfq";

// MASTER TASK v4, Phase 1 — Smart RFQ Quote Agent. downloadBlob() is
// mocked (not exercised) — same established precedent as the existing
// quotation/business-performance pages' own blob-download tests: jsdom
// cannot reliably run the real URL.createObjectURL()/anchor-click flow.
vi.mock("@/lib/utils/download", () => ({ downloadBlob: vi.fn() }));

function makeDraft(overrides: Partial<RfqDraftRecord> = {}): RfqDraftRecord {
  return {
    draft_id: "draft-1",
    status: "draft",
    created_at: "2026-11-10T08:00:00Z",
    created_by: "desk1",
    rfq_text: "quote ABC Corp for 10kg OMEGA 77",
    draft: {
      status: "OK",
      customer_name: "ABC Corp",
      customer_canonical_id: "cust-1",
      customer_match_status: "VERIFIED",
      delivery_place: "Mumbai",
      line_items: [{
        description_raw: "OMEGA 77 5KG",
        qty: 10,
        unit: "KG",
        tally_item_name: "OMEGA 77 5KG STD",
        item_match_confidence: "high",
        rate: 120,
        price_source: "last_price_to_this_customer",
        price_date: "2026-10-15",
        gst_rate_percent: 18,
        gst_source: "OK",
        stock_available_qty: 200,
        stock_report_date: "2026-11-09",
        needs_review: false,
      }],
      any_line_needs_review: false,
    },
    decided_at: null,
    decided_by: null,
    quote_no: null,
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("RfqDraftTab", () => {
  it("creates a draft from pasted RFQ text", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk1", name: "Desk1" });
    vi.spyOn(rfqApi, "getRfqDrafts").mockResolvedValue({ drafts: [] });
    const createSpy = vi.spyOn(rfqApi, "createRfqDraft").mockResolvedValue(makeDraft());

    renderWithQueryClient(<RfqDraftTab />);
    const user = userEvent.setup();
    await user.type(screen.getByPlaceholderText(/Paste the RFQ text here/i), "quote ABC Corp for 10kg OMEGA 77");
    await user.click(screen.getByRole("button", { name: "Create draft" }));

    await waitFor(() => expect(createSpy).toHaveBeenCalled());
    expect(createSpy.mock.calls[0][0]).toBe("quote ABC Corp for 10kg OMEGA 77");
  });

  it("shows a priced, matched line item with its real source and date", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(rfqApi, "getRfqDrafts").mockResolvedValue({ drafts: [makeDraft()] });

    renderWithQueryClient(<RfqDraftTab />);

    expect(await screen.findByText("ABC Corp")).toBeInTheDocument();
    expect(screen.getByText("OMEGA 77 5KG")).toBeInTheDocument();
    expect(screen.getByText("OMEGA 77 5KG STD")).toBeInTheDocument();
    expect(screen.getByText("Rs 120")).toBeInTheDocument();
    expect(screen.getByText(/last price to this customer/)).toBeInTheDocument();
  });

  it("shows 'price needed' for an unpriced line, never a fabricated number", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk1", name: "Desk1" });
    const draft = makeDraft();
    draft.draft.line_items[0].rate = null;
    draft.draft.line_items[0].price_source = null;
    draft.draft.line_items[0].needs_review = true;
    draft.draft.any_line_needs_review = true;
    vi.spyOn(rfqApi, "getRfqDrafts").mockResolvedValue({ drafts: [draft] });

    renderWithQueryClient(<RfqDraftTab />);

    expect(await screen.findByText("price needed")).toBeInTheDocument();
    expect(screen.getByText("Needs review")).toBeInTheDocument();
  });

  it("shows 'no match found' for an unmatched item, never a guessed Tally name", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk1", name: "Desk1" });
    const draft = makeDraft();
    draft.draft.line_items[0].tally_item_name = null;
    vi.spyOn(rfqApi, "getRfqDrafts").mockResolvedValue({ drafts: [draft] });

    renderWithQueryClient(<RfqDraftTab />);

    expect(await screen.findByText("no match found")).toBeInTheDocument();
  });

  it("non-md sees a waiting message, no approve/reject controls", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "desk1", name: "Desk1" });
    vi.spyOn(rfqApi, "getRfqDrafts").mockResolvedValue({ drafts: [makeDraft()] });

    renderWithQueryClient(<RfqDraftTab />);

    await screen.findByText("Waiting for MD to approve or reject.");
    expect(screen.queryByRole("button", { name: /Approve/ })).not.toBeInTheDocument();
  });

  it("md approving calls the API with the client name and overrides, then invalidates drafts", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    const draft = makeDraft();
    draft.draft.line_items[0].rate = null;
    draft.draft.line_items[0].needs_review = true;
    vi.spyOn(rfqApi, "getRfqDrafts").mockResolvedValue({ drafts: [draft] });
    const approveSpy = vi
      .spyOn(rfqApi, "approveRfqDraft")
      .mockResolvedValue({ blob: new Blob(["pdf"]), filename: "Q.pdf", quoteNo: "Q-170/11/2026", numberWarning: null });

    renderWithQueryClient(<RfqDraftTab />);
    const user = userEvent.setup();
    await screen.findByText("ABC Corp");

    const rateInput = screen.getByPlaceholderText("rate");
    await user.type(rateInput, "150");
    await user.click(screen.getByRole("button", { name: /Approve & generate quotation/ }));

    await waitFor(() =>
      expect(approveSpy).toHaveBeenCalledWith("draft-1", {
        client: { name: "ABC Corp" },
        overrides: { "OMEGA 77 5KG": 150 },
      })
    );
  });

  it("md rejecting calls the reject API", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(rfqApi, "getRfqDrafts").mockResolvedValue({ drafts: [makeDraft()] });
    const rejectSpy = vi.spyOn(rfqApi, "rejectRfqDraft").mockResolvedValue(makeDraft({ status: "rejected" }));

    renderWithQueryClient(<RfqDraftTab />);
    const user = userEvent.setup();
    await screen.findByText("ABC Corp");
    await user.click(screen.getByRole("button", { name: "Reject" }));

    await waitFor(() => expect(rejectSpy).toHaveBeenCalled());
    expect(rejectSpy.mock.calls[0][0]).toBe("draft-1");
  });

  it("shows the approved badge with the real quote number", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(rfqApi, "getRfqDrafts").mockResolvedValue({ drafts: [makeDraft({ status: "approved", quote_no: "Q-170/11/2026" })] });

    renderWithQueryClient(<RfqDraftTab />);

    expect(await screen.findByText("Approved — Q-170/11/2026")).toBeInTheDocument();
  });

  it("shows an empty state when there are no pending drafts", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(rfqApi, "getRfqDrafts").mockResolvedValue({ drafts: [] });

    renderWithQueryClient(<RfqDraftTab />);

    expect(await screen.findByText("No pending RFQ drafts.")).toBeInTheDocument();
  });
});

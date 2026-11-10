import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithQueryClient } from "./test-utils";
import { UnifiedPendingList } from "@/components/approvals/unified-pending-list";
import * as api from "@/lib/api/approvals";
import type { UnifiedPendingItem } from "@/types/approvals";

// MASTER TASK v4, Phase 7 — unified pending-actions list.

function makeItem(overrides: Partial<UnifiedPendingItem> = {}): UnifiedPendingItem {
  return {
    source_type: "rfq",
    item_id: "draft-1",
    title: "RFQ quotation for ABC Corp",
    summary: "quote 10kg omega 77",
    created_at: "2026-11-10T08:00:00Z",
    created_by: "desk1",
    related_page: "/quotations?tab=rfq",
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("UnifiedPendingList", () => {
  it("shows an empty state when nothing is pending", async () => {
    vi.spyOn(api, "listUnifiedPendingApprovals").mockResolvedValue({ pending: [], total_pending: 0, counts_by_source: {}, source_errors: {} });
    renderWithQueryClient(<UnifiedPendingList />);
    expect(await screen.findByText("Nothing pending")).toBeInTheDocument();
  });

  it("shows a real pending item with its source label and a Review link", async () => {
    vi.spyOn(api, "listUnifiedPendingApprovals").mockResolvedValue({
      pending: [makeItem()],
      total_pending: 1,
      counts_by_source: { rfq: 1 },
      source_errors: {},
    });
    renderWithQueryClient(<UnifiedPendingList />);

    expect(await screen.findByText("RFQ quotation for ABC Corp")).toBeInTheDocument();
    expect(screen.getByText("Quotation (RFQ)")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Review" })).toHaveAttribute("href", "/quotations?tab=rfq");
  });

  it("rejecting with a reason calls the API", async () => {
    vi.spyOn(api, "listUnifiedPendingApprovals").mockResolvedValue({
      pending: [makeItem()],
      total_pending: 1,
      counts_by_source: { rfq: 1 },
      source_errors: {},
    });
    const rejectSpy = vi.spyOn(api, "rejectUnifiedPendingApproval").mockResolvedValue({ status: "rejected" });

    renderWithQueryClient(<UnifiedPendingList />);
    const user = userEvent.setup();
    await screen.findByText("RFQ quotation for ABC Corp");
    await user.click(screen.getByRole("button", { name: "Reject" }));
    await user.type(screen.getByPlaceholderText("Reason (optional)"), "wrong pricing");
    await user.click(screen.getByRole("button", { name: "Confirm reject" }));

    await waitFor(() => expect(rejectSpy).toHaveBeenCalled());
    expect(rejectSpy.mock.calls[0]).toEqual(["rfq", "draft-1", "wrong pricing"]);
  });

  it("a management_action item has no reject button (its own review flow already exists)", async () => {
    vi.spyOn(api, "listUnifiedPendingApprovals").mockResolvedValue({
      pending: [makeItem({ source_type: "management_action", item_id: "act-1", title: "Contact ABC Corp", related_page: "/approvals" })],
      total_pending: 1,
      counts_by_source: { management_action: 1 },
      source_errors: {},
    });
    renderWithQueryClient(<UnifiedPendingList />);
    await screen.findByText("Contact ABC Corp");
    expect(screen.queryByRole("button", { name: "Reject" })).not.toBeInTheDocument();
  });

  it("shows multiple source types together", async () => {
    vi.spyOn(api, "listUnifiedPendingApprovals").mockResolvedValue({
      pending: [
        makeItem(),
        makeItem({ source_type: "payment_chaser", item_id: "pc-1", title: "Payment reminder — XYZ", related_page: "/outstanding" }),
      ],
      total_pending: 2,
      counts_by_source: { rfq: 1, payment_chaser: 1 },
      source_errors: {},
    });
    renderWithQueryClient(<UnifiedPendingList />);
    expect(await screen.findByText("RFQ quotation for ABC Corp")).toBeInTheDocument();
    expect(screen.getByText("Payment reminder — XYZ")).toBeInTheDocument();
  });
});

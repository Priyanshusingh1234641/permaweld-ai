import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import CustomerIdentityReviewPage from "@/app/(dashboard)/customer-identity-review/page";
import * as reviewApi from "@/lib/api/customer-identity-review";
import * as customer360Api from "@/lib/api/customer-360";
import type { PendingIdentityReview } from "@/types/customer-identity-review";
import type { Customer360 } from "@/types/customer-360";

// Phase 30 — Customer Identity Review UI. Confirms the frontend only ever
// sends decisions the existing backend contract
// (agent_core.customer_identity.review.resolve_review) already accepts,
// never auto-selects a CONFLICT candidate, and stays MD-only.

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

function makeMatchReview(overrides: Partial<PendingIdentityReview> = {}): PendingIdentityReview {
  return {
    review_id: "review_1",
    candidate_display_name: "ABC Industries Pvt Ltd",
    candidate_normalized_name: "abc industries pvt ltd",
    source_system: "tally_history",
    matched_canonical_id: "cust_aaa",
    similarity_score: 0.94,
    status: "REVIEW_REQUIRED",
    created_at: "2026-09-01T09:00:00Z",
    resolved_at: null,
    resolved_by: null,
    resolution_note: null,
    resolution_canonical_id: null,
    conflicting_canonical_id: null,
    history: [],
    ...overrides,
  };
}

function makeConflictReview(): PendingIdentityReview {
  return makeMatchReview({
    review_id: "review_2",
    candidate_display_name: "ABC Ind.",
    candidate_normalized_name: "abc ind.",
    matched_canonical_id: "cust_aaa",
    conflicting_canonical_id: "cust_bbb",
    similarity_score: 0.91,
  });
}

function makeCustomer360(id: string, displayName: string): Customer360 {
  return {
    canonical_customer_id: id,
    identity: { display_name: displayName, normalized_customer_name: displayName.toLowerCase(), match_method: "NEW", match_confidence: 1 },
    aliases: [],
    first_seen: "2026-01-01",
    last_seen: "2026-06-01",
    sales_history: { total_sales: 10000, sales_count: 3, last_sale_date: "2026-06-01" },
    products_purchased: [],
    total_records: 3,
    data_completeness_note: "All connected sources returned at least one record.",
  };
}

beforeEach(() => {
  useAuthStore.setState({ accessToken: "t", user: { username: "md.user", role: "md", name: "MD" } });
  vi.spyOn(customer360Api, "getCustomer360").mockImplementation(async (id: string) =>
    makeCustomer360(id, id === "cust_aaa" ? "ABC INDUSTRIES PVT LTD" : "ABC INDUSTRIES LTD")
  );
  vi.spyOn(customer360Api, "getCustomerIdentityLookup").mockResolvedValue({
    status: "VERIFIED",
    canonical_customer_id: "cust_aaa",
    candidate_canonical_id: null,
    conflicting_candidate_id: null,
    tier: 1,
    confidence: 1,
    reason: "exact normalized match",
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.setState({ accessToken: null, user: null });
});

describe("Customer Identity Review page", () => {
  it("is md-only — a desk role sees nothing", () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "desk1.user", role: "desk1", name: "Desk One" } });
    vi.spyOn(reviewApi, "getPendingIdentityReviews").mockResolvedValue({ reviews: [] });
    renderWithQueryClient(<CustomerIdentityReviewPage />);
    expect(screen.queryByText(/pending review/i)).not.toBeInTheDocument();
  });

  it("md user can access the page and sees the pending review count", async () => {
    vi.spyOn(reviewApi, "getPendingIdentityReviews").mockResolvedValue({ reviews: [makeMatchReview()] });
    renderWithQueryClient(<CustomerIdentityReviewPage />);
    expect(await screen.findByText("1 pending review")).toBeInTheDocument();
  });

  it("shows an honest empty state when there are zero pending reviews", async () => {
    vi.spyOn(reviewApi, "getPendingIdentityReviews").mockResolvedValue({ reviews: [] });
    renderWithQueryClient(<CustomerIdentityReviewPage />);
    expect(await screen.findByText("No pending identity reviews")).toBeInTheDocument();
  });

  it("MATCH_REVIEW_REQUIRED shows exactly one candidate and a Confirm match action", async () => {
    vi.spyOn(reviewApi, "getPendingIdentityReviews").mockResolvedValue({ reviews: [makeMatchReview()] });
    renderWithQueryClient(<CustomerIdentityReviewPage />);
    expect(await screen.findByText("MATCH_REVIEW_REQUIRED")).toBeInTheDocument();
    expect(await screen.findByText("Candidate A")).toBeInTheDocument();
    expect(screen.queryByText("Candidate B")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirm match" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /select candidate/i })).not.toBeInTheDocument();
  });

  it("CONFLICT shows both candidates and never auto-selects either", async () => {
    vi.spyOn(reviewApi, "getPendingIdentityReviews").mockResolvedValue({ reviews: [makeConflictReview()] });
    renderWithQueryClient(<CustomerIdentityReviewPage />);
    expect(await screen.findByText("CONFLICT")).toBeInTheDocument();
    expect(await screen.findByText("Candidate A")).toBeInTheDocument();
    expect(await screen.findByText("Candidate B")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Select Candidate A" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Select Candidate B" })).toBeInTheDocument();
    // No confirmation dialog is open until the reviewer explicitly clicks one.
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("selecting Candidate A sends target_canonical_customer_id = matched_canonical_id", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(reviewApi, "getPendingIdentityReviews").mockResolvedValue({ reviews: [makeConflictReview()] });
    const resolveSpy = vi.spyOn(reviewApi, "resolveIdentityReview").mockResolvedValue(makeConflictReview());
    renderWithQueryClient(<CustomerIdentityReviewPage />);

    await user.click(await screen.findByRole("button", { name: "Select Candidate A" }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText(/candidate b.*will not be linked/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Confirm" }));

    await waitFor(() =>
      expect(resolveSpy).toHaveBeenCalledWith(
        "review_2",
        expect.objectContaining({ decision: "VERIFIED", target_canonical_customer_id: "cust_aaa" })
      )
    );
  });

  it("selecting Candidate B sends target_canonical_customer_id = conflicting_canonical_id", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(reviewApi, "getPendingIdentityReviews").mockResolvedValue({ reviews: [makeConflictReview()] });
    const resolveSpy = vi.spyOn(reviewApi, "resolveIdentityReview").mockResolvedValue(makeConflictReview());
    renderWithQueryClient(<CustomerIdentityReviewPage />);

    await user.click(await screen.findByRole("button", { name: "Select Candidate B" }));
    await user.click(await screen.findByRole("button", { name: "Confirm" }));

    await waitFor(() =>
      expect(resolveSpy).toHaveBeenCalledWith(
        "review_2",
        expect.objectContaining({ decision: "VERIFIED", target_canonical_customer_id: "cust_bbb" })
      )
    );
  });

  it("an ordinary MATCH_REVIEW_REQUIRED confirm never sends an explicit target (backend default applies)", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(reviewApi, "getPendingIdentityReviews").mockResolvedValue({ reviews: [makeMatchReview()] });
    const resolveSpy = vi.spyOn(reviewApi, "resolveIdentityReview").mockResolvedValue(makeMatchReview());
    renderWithQueryClient(<CustomerIdentityReviewPage />);

    await user.click(await screen.findByRole("button", { name: "Confirm match" }));
    await user.click(await screen.findByRole("button", { name: "Confirm" }));

    await waitFor(() =>
      expect(resolveSpy).toHaveBeenCalledWith(
        "review_1",
        expect.objectContaining({ decision: "VERIFIED", target_canonical_customer_id: undefined })
      )
    );
  });

  it("reject sends decision REJECTED, matching the existing backend's create-new-customer semantics", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(reviewApi, "getPendingIdentityReviews").mockResolvedValue({ reviews: [makeMatchReview()] });
    const resolveSpy = vi.spyOn(reviewApi, "resolveIdentityReview").mockResolvedValue(makeMatchReview({ status: "REJECTED" }));
    renderWithQueryClient(<CustomerIdentityReviewPage />);

    await user.click(await screen.findByRole("button", { name: "Reject / create separate customer" }));
    expect(await screen.findByText(/will NOT be linked to any existing canonical customer/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Confirm" }));

    await waitFor(() => expect(resolveSpy).toHaveBeenCalledWith("review_1", expect.objectContaining({ decision: "REJECTED" })));
  });
});

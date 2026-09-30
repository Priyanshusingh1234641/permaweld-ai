import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { Customer360Section } from "@/components/customer/customer-360-section";
import * as customer360Api from "@/lib/api/customer-360";
import type { Customer360 } from "@/types/customer-360";

// Phase 30 regression: agent_core.customer_identity.matcher's EXACT
// constant is literally the string "VERIFIED" (matcher.py: `EXACT =
// "VERIFIED"`) — the identity lookup API never returns "EXACT". This
// component originally checked `status === "EXACT"`, which could never be
// true, so a genuinely resolved (VERIFIED) customer always fell through to
// the "not resolved yet" branch and Customer 360 never rendered. Caught by
// `next build`'s TypeScript check while building Phase 30's review UI
// (same CustomerIdentityLookup type), fixed here.
describe("Customer360Section", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders the real Customer 360 view for a VERIFIED (exact) identity match", async () => {
    vi.spyOn(customer360Api, "getCustomerIdentityLookup").mockResolvedValue({
      status: "VERIFIED",
      canonical_customer_id: "cust_aaa",
      candidate_canonical_id: null,
      conflicting_candidate_id: null,
      tier: 1,
      confidence: 1,
      reason: "exact normalized match",
    });
    const c360: Customer360 = {
      canonical_customer_id: "cust_aaa",
      identity: { display_name: "ABC INDUSTRIES", normalized_customer_name: "abc industries", match_method: "EXACT", match_confidence: 1 },
      aliases: [],
      first_seen: "2026-01-01",
      last_seen: "2026-06-01",
      products_purchased: [],
      total_records: 2,
      data_completeness_note: "All connected sources returned at least one record.",
    };
    vi.spyOn(customer360Api, "getCustomer360").mockResolvedValue(c360);

    renderWithQueryClient(<Customer360Section clientName="ABC INDUSTRIES" />);

    expect(await screen.findByText("Customer Identity")).toBeInTheDocument();
    expect(await screen.findByText(/ABC INDUSTRIES/)).toBeInTheDocument();
    expect(screen.queryByText("REVIEW REQUIRED")).not.toBeInTheDocument();
  });

  it("shows the pending-review notice, never a fabricated 360, when the name is only a possible match", async () => {
    vi.spyOn(customer360Api, "getCustomerIdentityLookup").mockResolvedValue({
      status: "MATCH_REVIEW_REQUIRED",
      canonical_customer_id: null,
      candidate_canonical_id: "cust_bbb",
      conflicting_candidate_id: null,
      tier: 4,
      confidence: 0.92,
      reason: "possible match — human review required",
    });

    renderWithQueryClient(<Customer360Section clientName="ABC IND" />);

    expect(await screen.findByText("REVIEW REQUIRED")).toBeInTheDocument();
    expect(screen.queryByText("Customer Identity")).not.toBeInTheDocument();
  });
});

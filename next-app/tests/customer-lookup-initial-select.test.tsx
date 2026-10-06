import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import { CustomerLookupContent } from "@/app/(dashboard)/customer-lookup/page";
import * as clientProfileApi from "@/lib/api/client-profile";
import * as customer360Api from "@/lib/api/customer-360";
import type { ClientProfileData } from "@/types/client-profile";
import type { CustomerIdentityLookup } from "@/types/customer-360";

// Phase 72 — OPEN_CUSTOMER ui_action support. "ABC Engineers ka outstanding
// batao" → clicking "Open customer" should land here with ABC Engineers
// already selected, not a blank picker the user must search again.

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("customer=ABC+Engineers"),
}));

function makeProfile(overrides: Partial<ClientProfileData> = {}): ClientProfileData {
  return {
    client: "ABC Engineers",
    sales_revenue: 500000,
    sales_transactions: 5,
    sales_history: [],
    billed: 500000,
    collected: 400000,
    billing_history: [],
    tender_count: 0,
    tender_value: 0,
    tenders: [],
    outstanding: 100000,
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("CustomerLookupContent initial selection from ?customer= (Phase 72)", () => {
  it("pre-selects the customer named in the query param and shows their real profile", async () => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(clientProfileApi, "getClientList").mockResolvedValue({ clients: ["ABC Engineers", "XYZ Pvt Ltd"] });
    vi.spyOn(clientProfileApi, "getClientProfile").mockResolvedValue(makeProfile());
    // UNMATCHED keeps useCustomer360 disabled — out of scope for this test.
    const unmatched: CustomerIdentityLookup = {
      status: "UNMATCHED",
      canonical_customer_id: null,
      candidate_canonical_id: null,
      conflicting_candidate_id: null,
      tier: null,
      confidence: null,
      reason: "not verified",
    };
    vi.spyOn(customer360Api, "getCustomerIdentityLookup").mockResolvedValue(unmatched);

    renderWithQueryClient(<CustomerLookupContent />);

    expect(await screen.findByText("₹1,00,000")).toBeInTheDocument(); // outstanding, real data
    expect(clientProfileApi.getClientProfile).toHaveBeenCalledWith("ABC Engineers");
  });
});

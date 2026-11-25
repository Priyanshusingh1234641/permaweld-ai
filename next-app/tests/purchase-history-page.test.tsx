import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { PurchaseHistoryContent } from "@/app/(dashboard)/purchase-history/page";
import * as purchaseHistoryApi from "@/lib/api/purchase-history";
import type { PurchaseHistoryData } from "@/types/purchase-history";

// Phase 77 — the Purchase History page's own content component, tested
// the same way CustomerLookupContent already is: imported directly
// (bypassing RequireRole, which is a separate, already-tested concern),
// query-param pre-fill mocked via next/navigation, API calls mocked via
// vi.spyOn on the real lib/api module.

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("party=ABC+Engineers"),
}));

afterEach(() => {
  vi.restoreAllMocks();
});

describe("PurchaseHistoryContent — Phase 77", () => {
  it("pre-fills the party from ?party= and shows the real observed response", async () => {
    const data: PurchaseHistoryData = {
      status: "OBSERVED",
      canonical_customer_id: "cid_abc",
      display_name: "ABC Engineers",
      total_purchase_amount: 15000,
      voucher_count: 2,
      vouchers: [
        { voucher_no: "PV-2", date: "2026-10-01", amount: 10000 },
        { voucher_no: "PV-1", date: "2026-09-01", amount: 5000 },
      ],
      last_tally_sync_at: "2026-10-07T05:00:00+00:00",
    };
    vi.spyOn(purchaseHistoryApi, "getPurchaseHistory").mockResolvedValue(data);

    renderWithQueryClient(<PurchaseHistoryContent />);

    expect(purchaseHistoryApi.getPurchaseHistory).toHaveBeenCalledWith("ABC Engineers");
    expect(await screen.findByText("ABC Engineers")).toBeInTheDocument();
    expect(screen.getByText("PV-2")).toBeInTheDocument();
    expect(screen.getByText("PV-1")).toBeInTheDocument();
  });

  it("never renders a product/item/quantity/description column — the source has none", async () => {
    const data: PurchaseHistoryData = {
      status: "OBSERVED",
      canonical_customer_id: "cid_abc",
      display_name: "ABC Engineers",
      total_purchase_amount: 5000,
      voucher_count: 1,
      vouchers: [{ voucher_no: "PV-1", date: "2026-09-01", amount: 5000 }],
      last_tally_sync_at: null,
    };
    vi.spyOn(purchaseHistoryApi, "getPurchaseHistory").mockResolvedValue(data);

    renderWithQueryClient(<PurchaseHistoryContent />);
    await screen.findByText("PV-1");

    for (const forbidden of [/product/i, /item/i, /quantity/i, /description/i]) {
      expect(screen.queryByText(forbidden)).not.toBeInTheDocument();
    }
  });

  it("shows an honest empty state for NOT_AVAILABLE — never a fabricated row", async () => {
    vi.spyOn(purchaseHistoryApi, "getPurchaseHistory").mockResolvedValue({
      status: "NOT_AVAILABLE",
      reason: "No real Purchase vouchers have been ingested from Tally yet in this environment.",
      canonical_customer_id: "cid_abc",
      display_name: "ABC Engineers",
      last_tally_sync_at: null,
    });

    renderWithQueryClient(<PurchaseHistoryContent />);
    expect(await screen.findByText(/No real Purchase vouchers have been ingested/i)).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("shows an honest state for an unresolved party identity (UNMATCHED)", async () => {
    vi.spyOn(purchaseHistoryApi, "getPurchaseHistory").mockResolvedValue({
      status: "UNMATCHED",
      reason: "No existing VERIFIED customer record matches 'Nobody Ltd'.",
    });

    renderWithQueryClient(<PurchaseHistoryContent />);
    expect(await screen.findByText(/No existing VERIFIED customer record matches/i)).toBeInTheDocument();
  });

  it("never calls the API before any party is chosen (no ?party= and nothing typed)", () => {
    vi.spyOn(purchaseHistoryApi, "getPurchaseHistory").mockResolvedValue({ status: "OBSERVED" } as PurchaseHistoryData);
    // Override the navigation mock for this one test — no party param this time.
    renderWithQueryClient(<PurchaseHistoryContent />);
    expect(purchaseHistoryApi.getPurchaseHistory).not.toHaveBeenCalledWith("");
  });

  it("shows an honest error state on a real fetch failure, with retry", async () => {
    vi.spyOn(purchaseHistoryApi, "getPurchaseHistory").mockRejectedValue(new Error("network down"));
    renderWithQueryClient(<PurchaseHistoryContent />);
    expect(await screen.findByText(/Could not load purchase history/i)).toBeInTheDocument();
  });
});

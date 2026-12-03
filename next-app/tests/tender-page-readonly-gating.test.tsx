import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import TenderPage from "@/app/(dashboard)/tender/page";
import { useAuthStore } from "@/stores/auth-store";
import * as tenderApi from "@/lib/api/tender";
import * as dataEntryApi from "@/lib/api/data-entry";
import * as stockApi from "@/lib/api/stock";
import { EMPTY_DATA_ENTRY_META } from "@/types/data-entry";
import type { Role } from "@/types/auth";

// Same established pattern as tests/auth-guard.test.tsx — RequireRole
// calls router.replace("/unavailable") in an effect rather than rendering
// the destination page inline, so the real check for a denied role is
// that replace() was called with that path, not that /unavailable's own
// text appears (this render tree never reaches that page at all).
const replaceMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: replaceMock, push: vi.fn() }),
  useSearchParams: () => new URLSearchParams(""),
}));

// Urgent fix, 2026-12-03 — Bug 2: Lijo (desk1) clicking "Awarded" in the
// sidebar landed on /unavailable, because the sidebar's own role list
// (AWARDED_ROLES) already allowed desk1 but the /tender PAGE's own
// RequireRole (TENDER_ROLES) did not. Fixed by widening TENDER_ROLES to
// include desk1 (read) and aliasing AWARDED_ROLES to it so they can never
// diverge again (see role-permissions-contract.test.ts). This file checks
// the OTHER half: once desk1 can open the page at all, every write-only
// tab (New Tender, Parser, GeM Leads, GeM Keywords) must still be hidden
// — "Tenders read" does not mean "Tenders write".

function mockTenderDeps() {
  vi.spyOn(dataEntryApi, "getDataEntryMeta").mockResolvedValue(EMPTY_DATA_ENTRY_META);
  vi.spyOn(stockApi, "getStockProducts").mockResolvedValue({ products: [] });
  vi.spyOn(tenderApi, "getTenderOverview").mockResolvedValue({
    total_tenders: 0, total_value: 0, po_received: 0, top_client: "", win_rate: 0,
    po_status_breakdown: [], top_clients: [], top_products: [],
  });
  vi.spyOn(tenderApi, "getTenderData").mockResolvedValue({ rows: [] });
  vi.spyOn(tenderApi, "getTenderMeta").mockResolvedValue({
    states: ["Karnataka"], state_codes: { Karnataka: "29" }, next_offer_no: "PWL/OFF/2026/001",
  });
  vi.spyOn(tenderApi, "getSavedTenders").mockResolvedValue({ rows: [] });
  vi.spyOn(tenderApi, "getAwardedTenders").mockResolvedValue({ rows: [] });
  vi.spyOn(tenderApi, "getOfferOptions").mockResolvedValue({ options: [] });
}

beforeEach(() => {
  replaceMock.mockClear();
});

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.getState().clearSession();
});

function signIn(role: Role, username: string) {
  useAuthStore.getState().setSession("t", { username, role, name: username });
}

describe("TenderPage — Bug 2 fix: desk1 can open the page, read-only", () => {
  it("desk1 (Lijo) opens the page instead of being bounced to /unavailable", async () => {
    mockTenderDeps();
    signIn("desk1", "lijo");
    renderWithQueryClient(<TenderPage />);

    // Reaching the tab bar at all is the fix — before it, desk1 never
    // rendered anything here.
    expect(await screen.findByRole("tab", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Saved Tenders" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Awarded" })).toBeInTheDocument();
  });

  it("desk1 sees none of the write-only tabs", async () => {
    mockTenderDeps();
    signIn("desk1", "lijo");
    renderWithQueryClient(<TenderPage />);
    await screen.findByRole("tab", { name: "Overview" });

    for (const label of ["New Tender", "Parse Tender PDF", "GeM Leads", "GeM Keywords"]) {
      expect(screen.queryByRole("tab", { name: label })).not.toBeInTheDocument();
    }
  });

  it("desk2 (Mani, write) still sees every tab, including New Tender", async () => {
    mockTenderDeps();
    signIn("desk2", "mani");
    renderWithQueryClient(<TenderPage />);

    expect(await screen.findByRole("tab", { name: "New Tender" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Parse Tender PDF" })).toBeInTheDocument();
  });

  it("desk3/desk4 still cannot open the page at all", async () => {
    mockTenderDeps();
    signIn("desk3", "accounts");
    renderWithQueryClient(<TenderPage />);
    await waitFor(() => expect(replaceMock).toHaveBeenCalledWith("/unavailable"));
    expect(screen.queryByRole("tab", { name: "Overview" })).not.toBeInTheDocument();
  });
});

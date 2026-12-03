import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { InvoicesContent } from "@/app/(dashboard)/invoices/page";
import { useAuthStore } from "@/stores/auth-store";
import { mockInvoiceDeps } from "./new-invoice-duplicate-guard.test";

// Phase 83A — regression guard, in a separate file from
// invoices-page.test.tsx so the "?invoice=" mock there never leaks into
// this "no query param at all" case. The existing default behavior (New
// Invoice tab first, for a write-capable role) must be fully preserved
// for every visit that isn't carrying an OPEN_INVOICE ui_action.
//
// Updated 2026-12-03: the old assertion (`queryByPlaceholderText("Search
// invoice number…")`) checked for a placeholder the PART 5 list rework
// had already replaced with a labelled search box — it was passing
// VACUOUSLY (that text matches nothing in either tab, regardless of
// which one is actually shown), so it stopped being a real regression
// guard without anyone noticing. Fixed to check for real, tab-specific
// content, and to set a write-capable role — this page's "New Invoice"
// tab is now hidden entirely for a read-only role (desk3), which also
// means this test must sign in as someone who can actually see it.

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(""),
}));

beforeEach(() => {
  mockInvoiceDeps();
  useAuthStore.getState().setSession("t", { username: "lijo", role: "desk1", name: "Lijo" });
});

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.getState().clearSession();
});

describe("InvoicesContent — no regression when ?invoice= is absent", () => {
  it("defaults to the New Invoice tab for a write-capable role", async () => {
    renderWithQueryClient(<InvoicesContent />);
    expect(await screen.findByText("Save Invoice")).toBeInTheDocument();
    expect(screen.queryByLabelText("Search sales_invoices")).not.toBeInTheDocument();
  });
});

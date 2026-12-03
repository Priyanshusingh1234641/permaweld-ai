import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { InvoicesContent } from "@/app/(dashboard)/invoices/page";
import { useAuthStore } from "@/stores/auth-store";
import { mockInvoiceDeps } from "./new-invoice-duplicate-guard.test";
import * as pageHeader from "@/hooks/use-page-header";
import * as invoicesApi from "@/lib/api/invoices";

// Urgent fix, 2026-12-03, requirement 2: "Read-only users: show the
// list/view, hide Add/Edit/Save/Delete buttons." Before this, EVERY role
// in INVOICES_ROLES (including desk3, Accounts, who is read-only per the
// final matrix) saw the "New Invoice" tab unconditionally and would only
// discover they could not save AFTER trying and hitting a 403.

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(""),
}));

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.getState().clearSession();
});

describe("InvoicesContent — write controls hidden for a read-only role", () => {
  it("desk3 (Accounts, read-only) sees no 'New Invoice' tab and lands on the list", async () => {
    mockInvoiceDeps();
    vi.spyOn(invoicesApi, "getInvoices").mockResolvedValue({ invoices: [] });
    useAuthStore.getState().setSession("t", { username: "accounts", role: "desk3", name: "Accounts" });
    renderWithQueryClient(<InvoicesContent />);

    expect(screen.queryByRole("tab", { name: "New Invoice" })).not.toBeInTheDocument();
    expect(await screen.findByLabelText("Search sales_invoices")).toBeInTheDocument();
  });

  it("desk1 (Sales, write) still sees the New Invoice tab", async () => {
    mockInvoiceDeps();
    useAuthStore.getState().setSession("t", { username: "lijo", role: "desk1", name: "Lijo" });
    renderWithQueryClient(<InvoicesContent />);

    expect(await screen.findByRole("tab", { name: "New Invoice" })).toBeInTheDocument();
  });

  it("desk2 (Tender, now write per the final matrix) also sees the New Invoice tab — Bug 1's fix", async () => {
    mockInvoiceDeps();
    useAuthStore.getState().setSession("t", { username: "mani", role: "desk2", name: "Mani" });
    renderWithQueryClient(<InvoicesContent />);

    expect(await screen.findByRole("tab", { name: "New Invoice" })).toBeInTheDocument();
    expect(await screen.findByText("Save Invoice")).toBeInTheDocument();
  });

  it("the page header no longer claims it auto-deducts stock", async () => {
    // usePageHeader only pushes the title/subtitle into a Zustand store
    // that the TopBar (not rendered by this isolated render) displays —
    // asserting against rendered DOM text here would be checking text
    // that never renders in THIS test regardless of the subtitle string,
    // i.e. vacuously true either way. Spying on the hook call itself is
    // the real check.
    const spy = vi.spyOn(pageHeader, "usePageHeader");
    mockInvoiceDeps();
    useAuthStore.getState().setSession("t", { username: "lijo", role: "desk1", name: "Lijo" });
    renderWithQueryClient(<InvoicesContent />);
    await screen.findByRole("tab", { name: "New Invoice" });

    expect(spy).toHaveBeenCalledWith("Invoices", expect.not.stringMatching(/auto-deducts stock/i));
  });
});

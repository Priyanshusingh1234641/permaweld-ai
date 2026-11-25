import { describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { InvoicesContent } from "@/app/(dashboard)/invoices/page";

// Phase 83A — regression guard, in a separate file from
// invoices-page.test.tsx so the "?invoice=" mock there never leaks into
// this "no query param at all" case. The existing default behavior (New
// Invoice tab first) must be fully preserved for every visit that isn't
// carrying an OPEN_INVOICE ui_action.

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(""),
}));

describe("InvoicesContent — no regression when ?invoice= is absent", () => {
  it("defaults to the New Invoice tab, never the invoice list/search box", () => {
    renderWithQueryClient(<InvoicesContent />);
    expect(screen.queryByPlaceholderText("Search invoice number…")).not.toBeInTheDocument();
  });
});

import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { InvoicesContent } from "@/app/(dashboard)/invoices/page";
import * as invoicesApi from "@/lib/api/invoices";
import type { InvoiceRecord } from "@/types/invoices";

// Phase 83A — the Phase 83 audit found that OPEN_INVOICE's ui_action
// rendered and validated correctly on all three gates, but
// invoices/page.tsx never read "?invoice=" at all, so clicking the card
// always landed on the unfiltered New Invoice tab. This asserts the fix at
// the page level: the tab itself must switch, not just the list filter.
// Mirrors purchase-history-page.test.tsx's own fixed-mock pattern for
// next/navigation (one param set per test file).

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("invoice=INV-1042"),
}));

function makeInvoices(): InvoiceRecord[] {
  return [{ invoice_no: "INV-1042", invoice_date: "2026-06-11", client_name: "Demo Customer 20", items: [], grand_total: 21240, gst_amount: 1240 }];
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("InvoicesContent — Phase 83A OPEN_INVOICE fix", () => {
  it("switches to the All Invoices tab and pre-filters to the exact invoice when ?invoice= is present", async () => {
    vi.spyOn(invoicesApi, "getInvoices").mockResolvedValue({ invoices: makeInvoices() });

    renderWithQueryClient(<InvoicesContent />);

    expect(await screen.findByText(/Demo Customer 20/)).toBeInTheDocument();
    expect(screen.getByPlaceholderText("Search invoice number…")).toHaveValue("INV-1042");
  });
});

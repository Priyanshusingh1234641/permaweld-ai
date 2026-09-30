import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { QuotationIntelligenceTab } from "@/components/quotation/quotation-intelligence-tab";
import * as quotationApi from "@/lib/api/quotation";
import type { QuotationIntelligenceSummary } from "@/types/quotation";

afterEach(() => {
  vi.restoreAllMocks();
});

function makeSummary(overrides: Partial<QuotationIntelligenceSummary> = {}): QuotationIntelligenceSummary {
  return {
    total_quotations: 28,
    recent_quotations: [{ quote_no: "QP-03", client: "Demo Customer 33", date: "2026-04-10", grand_total: 22066 }],
    draft_quotations: { status: "DATA_NOT_AVAILABLE", reason: "This system has no draft-save step — a quotation is only logged after its PDF is generated." },
    possible_duplicates: { count: 0, groups: [] },
    data_source: "quote_log.json",
    ...overrides,
  };
}

describe("QuotationIntelligenceTab", () => {
  it("shows a loading state before data resolves", () => {
    vi.spyOn(quotationApi, "getQuotationIntelligenceSummary").mockReturnValue(new Promise(() => {}));
    renderWithQueryClient(<QuotationIntelligenceTab />);
    expect(screen.queryByText("Total Quotations")).not.toBeInTheDocument();
  });

  it("shows an error state with retry on failure", async () => {
    vi.spyOn(quotationApi, "getQuotationIntelligenceSummary").mockRejectedValue(new Error("down"));
    renderWithQueryClient(<QuotationIntelligenceTab />);
    expect(await screen.findByText(/Could not load quotation intelligence/)).toBeInTheDocument();
  });

  it("shows Data Not Available for Draft Quotations rather than a fabricated count", async () => {
    vi.spyOn(quotationApi, "getQuotationIntelligenceSummary").mockResolvedValue(makeSummary());
    renderWithQueryClient(<QuotationIntelligenceTab />);
    await screen.findByText("Total Quotations");
    expect(screen.getByText("Data Not Available")).toBeInTheDocument();
  });

  it("shows an honest empty state with zero possible duplicates", async () => {
    vi.spyOn(quotationApi, "getQuotationIntelligenceSummary").mockResolvedValue(makeSummary());
    renderWithQueryClient(<QuotationIntelligenceTab />);
    expect(await screen.findByText("No possible duplicates found")).toBeInTheDocument();
  });

  it("shows a real possible-duplicate group with its quote numbers", async () => {
    vi.spyOn(quotationApi, "getQuotationIntelligenceSummary").mockResolvedValue(
      makeSummary({
        possible_duplicates: {
          count: 1,
          groups: [{ client: "Demo Customer 19", date: "2026-04-06", quote_nos: ["LL/TN/2026-27/O-QTN/ DEVI/PMB -02", "QP-02"], count: 2 }],
        },
      })
    );
    renderWithQueryClient(<QuotationIntelligenceTab />);
    expect(await screen.findByText(/Demo Customer 19/)).toBeInTheDocument();
    expect(screen.getByText(/QP-02/)).toBeInTheDocument();
  });

  it("shows real recent quotations", async () => {
    vi.spyOn(quotationApi, "getQuotationIntelligenceSummary").mockResolvedValue(makeSummary());
    renderWithQueryClient(<QuotationIntelligenceTab />);
    expect(await screen.findByText("Demo Customer 33")).toBeInTheDocument();
  });
});

import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { BusinessIntelligencePanel } from "@/components/dashboard/business-intelligence-panel";
import * as businessIntelligenceApi from "@/lib/api/business-intelligence";
import type { BusinessIntelligenceSummary } from "@/types/business-intelligence";

// Phase 37 — Unified Business Intelligence Command Center panel. Every
// assertion checks that a field this component shows was actually present
// in the (mocked) real backend response — nothing here is fabricated by
// the component itself.

function makeSummary(overrides: Partial<BusinessIntelligenceSummary> = {}): BusinessIntelligenceSummary {
  return {
    status: "OBSERVED",
    generated_at: "2026-09-05T09:00:00Z",
    insights: [],
    what_needs_attention: [],
    total_insights: 0,
    counts_by_category: {},
    counts_by_severity: {},
    data_quality_by_category: {},
    tally_status: "TALLY_NOT_CONNECTED",
    identity_summary: { verified_customers: 0, pending_identity_reviews: 0 },
    source_modules_used: [],
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("BusinessIntelligencePanel", () => {
  it("shows a loading skeleton before the summary resolves", () => {
    vi.spyOn(businessIntelligenceApi, "getBusinessIntelligence").mockReturnValue(new Promise(() => {}));
    renderWithQueryClient(<BusinessIntelligencePanel />);
    expect(screen.getByText("Unified Business Intelligence")).toBeInTheDocument();
    expect(screen.queryByText("total insight(s)")).not.toBeInTheDocument();
  });

  it("shows an error state with retry when the summary fails to load", async () => {
    vi.spyOn(businessIntelligenceApi, "getBusinessIntelligence").mockRejectedValue(new Error("down"));
    renderWithQueryClient(<BusinessIntelligencePanel />);
    expect(await screen.findByText("Could not load Unified Business Intelligence.")).toBeInTheDocument();
  });

  it("renders real totals, category counts, and a Tally-connected badge", async () => {
    vi.spyOn(businessIntelligenceApi, "getBusinessIntelligence").mockResolvedValue(
      makeSummary({
        total_insights: 3,
        counts_by_category: { STOCK_ATTENTION: 2, TALLY_ATTENTION: 1 },
        counts_by_severity: { CRITICAL: 1, MEDIUM: 2 },
        tally_status: "CONNECTED_WITH_HISTORICAL_DATA",
        identity_summary: { verified_customers: 708, pending_identity_reviews: 5 },
      })
    );
    renderWithQueryClient(<BusinessIntelligencePanel />);
    expect(await screen.findByText("3")).toBeInTheDocument();
    expect(screen.getByText("total insight(s)")).toBeInTheDocument();
    expect(screen.getAllByText("1").length).toBeGreaterThan(0); // critical+high = 1 (also a category count)
    expect(screen.getByText("TALLY CONNECTED")).toBeInTheDocument();
    expect(screen.getByText(/708 VERIFIED customer\(s\), 5 pending identity review\(s\)/)).toBeInTheDocument();
  });

  it("shows the real severity, source module, and data-quality label for an attention item — never a fabricated one", async () => {
    vi.spyOn(businessIntelligenceApi, "getBusinessIntelligence").mockResolvedValue(
      makeSummary({
        total_insights: 1,
        what_needs_attention: [
          {
            insight_id: "iss_0000000000000002",
            issue_key: "category=STOCK_ATTENTION|issue_type=CRITICAL_STOCK",
            category: "STOCK_ATTENTION",
            title: "Critical Stock",
            summary: "1 product at critical stock.",
            severity: "CRITICAL",
            source_modules: ["InventoryAgent", "stock_intelligence_service"],
            evidence: {},
            calculation_reason: "InventoryAgent alert",
            data_quality: "SUFFICIENT",
            generated_at: "2026-09-05T09:00:00Z",
          },
        ],
      })
    );
    renderWithQueryClient(<BusinessIntelligencePanel />);
    expect(await screen.findByText("Critical Stock")).toBeInTheDocument();
    expect(screen.getByText("1 product at critical stock.")).toBeInTheDocument();
    expect(screen.getByText("CRITICAL")).toBeInTheDocument();
    expect(screen.getByText("Source: InventoryAgent, stock_intelligence_service")).toBeInTheDocument();
    expect(screen.getByText("SUFFICIENT")).toBeInTheDocument();
  });

  it("shows the existing Recommendation Feed reference instead of a duplicate recommendation", async () => {
    vi.spyOn(businessIntelligenceApi, "getBusinessIntelligence").mockResolvedValue(
      makeSummary({
        total_insights: 1,
        what_needs_attention: [
          {
            insight_id: "iss_0000000000000003",
            issue_key: "category=CUSTOMER_ATTENTION|issue_type=OUTSTANDING_EXPOSURE|customer=cust-1",
            category: "CUSTOMER_ATTENTION",
            title: "Acme Ltd — meaningful outstanding exposure",
            summary: "Classified CRITICAL risk.",
            severity: "CRITICAL",
            source_modules: ["OutstandingAgent (collection_priority)"],
            evidence: {},
            calculation_reason: "existing risk classification",
            data_quality: "SUFFICIENT",
            generated_at: "2026-09-05T09:00:00Z",
            existing_recommendation_reference: { recommendation: "Review Acme Ltd", source: "OutstandingAgent" },
          },
        ],
      })
    );
    renderWithQueryClient(<BusinessIntelligencePanel />);
    expect(await screen.findByText(/Already tracked in Recommendation Feed/)).toBeInTheDocument();
    expect(screen.getByText(/Review Acme Ltd/)).toBeInTheDocument();
  });

  it("links each category to its real source module page", async () => {
    vi.spyOn(businessIntelligenceApi, "getBusinessIntelligence").mockResolvedValue(makeSummary());
    renderWithQueryClient(<BusinessIntelligencePanel />);
    const link = await screen.findByRole("link", { name: /Cash \/ Outstanding/ });
    expect(link).toHaveAttribute("href", "/outstanding");
  });
});

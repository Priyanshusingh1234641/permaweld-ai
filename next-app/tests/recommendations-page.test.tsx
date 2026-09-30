import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { RecommendationsContent } from "@/app/(dashboard)/recommendations/page";
import * as dailyIntelligenceApi from "@/lib/api/daily-intelligence";
import type { DailySummary } from "@/types/daily-summary";

// Phase 12, Part 3 — Smart Business Recommendation Engine page tests.
// Reuses the exact same daily-summary query Command Center already uses
// (same query key, same cache) — this page only renders its
// recommendation_feed field, already computed server-side.

function makeDailySummary(overrides: Partial<DailySummary> = {}): DailySummary {
  return {
    generated_at: "2026-09-05T09:00:00Z",
    role: "md",
    sales: { status: "success", summary: "ok", data: {}, findings: [], recommendations: [], risk_level: "low", errors: [], most_recent_day: { status: "DATA_NOT_AVAILABLE" } },
    outstanding: { status: "success", summary: "ok", data: {}, findings: [], recommendations: [], risk_level: "low", errors: [] },
    stock: { status: "success", summary: "ok", data: {}, findings: [], recommendations: [], risk_level: "low", errors: [], stock_value_sqlite_freshness_warning: null },
    risks: { status: "success", summary: "ok", data: {}, findings: [], recommendations: [], risk_level: "low", errors: [] },
    automation_status: { system_status: "healthy", kill_switch: { active: false }, active_workflows: 0 },
    briefing: { generated_by: "deterministic template composition (not an LLM call)", sections: { sales: [], outstanding: [], stock: [], risks: [], actions: [] } },
    recommendation_feed: [],
    data_authority_note: "test",
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("RecommendationsContent", () => {
  it("shows a loading state before data resolves", () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockReturnValue(new Promise(() => {}));
    renderWithQueryClient(<RecommendationsContent />);
    expect(screen.queryByText("Recommendation Feed")).not.toBeInTheDocument();
  });

  it("shows an error state with retry on failure", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockRejectedValue(new Error("down"));
    renderWithQueryClient(<RecommendationsContent />);
    expect(await screen.findByText(/Could not load the recommendation feed/)).toBeInTheDocument();
  });

  it("shows an honest empty state when the feed is empty", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(makeDailySummary());
    renderWithQueryClient(<RecommendationsContent />);
    expect(await screen.findByText("No recommendations right now")).toBeInTheDocument();
  });

  it("renders every required field per recommendation and a link to the related page", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(
      makeDailySummary({
        recommendation_feed: [
          {
            recommendation: "Review Acme Industries",
            why: "Classified CRITICAL risk — total pending Rs 500,000 (OutstandingAgent's existing rule).",
            source: "OutstandingAgent (collection_priority)",
            data_quality: "derived",
            severity: "critical",
            related_page: "/outstanding",
          },
        ],
      })
    );
    renderWithQueryClient(<RecommendationsContent />);
    expect(await screen.findByText("Review Acme Industries")).toBeInTheDocument();
    expect(screen.getByText(/Classified CRITICAL risk/)).toBeInTheDocument();
    expect(screen.getByText("OutstandingAgent (collection_priority)")).toBeInTheDocument();
    expect(screen.getByText("derived")).toBeInTheDocument();
    expect(screen.getByText("CRITICAL")).toBeInTheDocument();
    const link = screen.getByRole("link", { name: /Open related page/ });
    expect(link).toHaveAttribute("href", "/outstanding");
  });

  it("sorts recommendations by severity, most severe first", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(
      makeDailySummary({
        recommendation_feed: [
          { recommendation: "Low item", why: "w", source: "s", data_quality: "real", severity: "low", related_page: "/stock" },
          { recommendation: "Critical item", why: "w", source: "s", data_quality: "real", severity: "critical", related_page: "/outstanding" },
        ],
      })
    );
    renderWithQueryClient(<RecommendationsContent />);
    await screen.findByText("Critical item");
    const items = screen.getAllByRole("listitem").map((li) => li.textContent);
    expect(items[0]).toContain("Critical item");
    expect(items[1]).toContain("Low item");
  });
});

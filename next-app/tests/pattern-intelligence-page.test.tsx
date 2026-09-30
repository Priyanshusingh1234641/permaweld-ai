import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import PatternIntelligencePage from "@/app/(dashboard)/pattern-intelligence/page";
import * as patternApi from "@/lib/api/pattern-intelligence";
import type { PatternRecord } from "@/types/pattern-intelligence";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

// Phase 32 — Pattern Intelligence UI. Confirms the page stays MD-only and
// renders only what the backend already computed — never a score/risk
// label, and an unresolved customer id never shows a fabricated pattern.

function makePattern(overrides: Partial<PatternRecord> = {}): PatternRecord {
  return {
    pattern_id: "pattern_1",
    scope: "BUSINESS",
    canonical_customer_id: null,
    pattern_type: "BUSINESS_SALES_TREND",
    status: "OBSERVED_CHANGE",
    summary: "Business sales amount increasing (100 -> 200, 100.0% change).",
    metrics: { direction: "INCREASING", pct_change: 100.0 },
    period: {},
    evidence_count: 10,
    source_categories: ["sales_data.xlsx"],
    generated_at: "2026-09-17T00:00:00Z",
    data_quality_status: "REAL_DATA",
    identity_status: null,
    provenance: {},
    ...overrides,
  };
}

beforeEach(() => {
  useAuthStore.setState({ accessToken: "t", user: { username: "md.user", role: "md", name: "MD" } });
});

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.setState({ accessToken: null, user: null });
});

describe("Pattern Intelligence page", () => {
  it("is md-only — a desk role sees nothing", () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "desk1.user", role: "desk1", name: "Desk One" } });
    vi.spyOn(patternApi, "getBusinessPatternIntelligence").mockResolvedValue({ status: "OK", patterns: [] });
    renderWithQueryClient(<PatternIntelligencePage />);
    expect(screen.queryByText(/Business Patterns/i)).not.toBeInTheDocument();
  });

  it("renders real business patterns for an md user", async () => {
    vi.spyOn(patternApi, "getBusinessPatternIntelligence").mockResolvedValue({ status: "OK", patterns: [makePattern()] });
    renderWithQueryClient(<PatternIntelligencePage />);
    expect(await screen.findByText(/BUSINESS SALES TREND/i)).toBeInTheDocument();
    expect(screen.getByText(/Business sales amount increasing/)).toBeInTheDocument();
  });

  it("shows an honest empty state when there are zero business patterns", async () => {
    vi.spyOn(patternApi, "getBusinessPatternIntelligence").mockResolvedValue({ status: "OK", patterns: [] });
    renderWithQueryClient(<PatternIntelligencePage />);
    expect(await screen.findByText("No business patterns available")).toBeInTheDocument();
  });

  it("never renders a risk/churn/score label", async () => {
    vi.spyOn(patternApi, "getBusinessPatternIntelligence").mockResolvedValue({ status: "OK", patterns: [makePattern()] });
    renderWithQueryClient(<PatternIntelligencePage />);
    await screen.findByText(/BUSINESS SALES TREND/i);
    expect(screen.queryByText(/churn/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/risk score/i)).not.toBeInTheDocument();
  });

  it("customer lookup for an unresolved id shows NOT_FOUND honestly, never a fabricated pattern", async () => {
    vi.spyOn(patternApi, "getBusinessPatternIntelligence").mockResolvedValue({ status: "OK", patterns: [] });
    const customerSpy = vi
      .spyOn(patternApi, "getCustomerPatternIntelligence")
      .mockResolvedValue({ status: "NOT_FOUND", canonical_customer_id: "cust_unknown", reason: "No VERIFIED canonical customer exists.", patterns: [] });

    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<PatternIntelligencePage />);

    await user.type(screen.getByLabelText(/canonical customer id/i), "cust_unknown");
    await user.click(screen.getByRole("button", { name: "Look up" }));

    expect(await screen.findByText("No VERIFIED canonical customer found")).toBeInTheDocument();
    expect(customerSpy).toHaveBeenCalledWith("cust_unknown");
  });
});

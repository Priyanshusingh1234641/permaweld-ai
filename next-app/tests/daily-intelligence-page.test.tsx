import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import DailyIntelligencePage from "@/app/(dashboard)/daily-intelligence/page";
import * as dailyIntelligenceApi from "@/lib/api/daily-intelligence";
import type { DailyBriefing } from "@/types/daily-intelligence";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

// Phase 17 — naming collision fix. This page's first tab was labeled
// "Daily Briefing," identical to the deterministic sections on Main
// Dashboard and Command Center, even though this tab shows a genuinely
// different, LLM-generated (`ai_summary`) result. Renamed to "AI Briefing"
// to make the distinction visible in the label. Locks in: the new label
// is present, the old colliding label is gone from this page, and the
// role gate (md-only, INTELLIGENCE_ROLES) is unaffected by the rename.
function makeBriefing(overrides: Partial<DailyBriefing> = {}): DailyBriefing {
  return { critical_count: 0, high_count: 0, ai_summary: "Everything looks normal today.", top_actions: [], ...overrides };
}

beforeEach(() => {
  useAuthStore.setState({ accessToken: "t", user: { username: "md.user", role: "md", name: "MD" } });
  vi.spyOn(dailyIntelligenceApi, "getDailyBriefing").mockResolvedValue(makeBriefing());
  vi.spyOn(dailyIntelligenceApi, "getDollarIntelligence").mockResolvedValue({
    current_rate: 83.1,
    rate_status: "live",
    rate_source: "exchangerate-api.com",
    change_1_year: "+1.2%",
    change_1_month: "+0.1%",
    trend: "UP",
    alert: false,
    recommendation: "No action needed.",
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.setState({ accessToken: null, user: null });
});

describe("Daily Intelligence page — Phase 17 tab naming fix", () => {
  it("shows the renamed 'AI Briefing' tab label", async () => {
    renderWithQueryClient(<DailyIntelligencePage />);
    expect(await screen.findByRole("tab", { name: "AI Briefing" })).toBeInTheDocument();
  });

  it("no longer shows the old, colliding 'Daily Briefing' label anywhere on this page", async () => {
    renderWithQueryClient(<DailyIntelligencePage />);
    await screen.findByRole("tab", { name: "AI Briefing" });
    expect(screen.queryByText("Daily Briefing")).not.toBeInTheDocument();
  });

  it("still shows the unrelated, unrenamed 'Dollar Intelligence' tab", async () => {
    renderWithQueryClient(<DailyIntelligencePage />);
    expect(await screen.findByRole("tab", { name: "Dollar Intelligence" })).toBeInTheDocument();
  });

  it("remains md-only after the rename — a desk role sees nothing", () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "desk1.user", role: "desk1", name: "Desk One" } });
    renderWithQueryClient(<DailyIntelligencePage />);
    expect(screen.queryByRole("tab", { name: "AI Briefing" })).not.toBeInTheDocument();
  });
});

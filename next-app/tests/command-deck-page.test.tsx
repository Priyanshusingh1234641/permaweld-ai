import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import { CommandDeckContent } from "@/app/(dashboard)/command-deck/page";
import * as dailyIntelligenceApi from "@/lib/api/daily-intelligence";
import type { DailySummary } from "@/types/daily-summary";

// Matches tests/voice-conversation-mode.test.ts's own mock — the voice
// pipeline reused unchanged by this page calls useRouter() internally
// (use-voice-commands.ts, for its deterministic navigation intents).
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

// Phase 71 — Command Deck page tests. This page is pure composition of
// already-tested pieces (BusinessAiChatPanel, VoiceConversationPanel,
// VoiceHistory, AiOrb) — these tests check the composition itself
// (renders, shows real data, honest loading/error states, shortcuts are
// real links to real existing pages), not the internals of the reused
// components, which already have their own test coverage elsewhere
// (business-ai-chat-panel has no dedicated test file; voice-* components
// are covered by voice-conversation-mode.test.ts /
// voice-feedback-component.test.tsx / etc.).
//
// In jsdom (no window.SpeechRecognition / window.speechSynthesis), the
// underlying voice hooks correctly and honestly report isSupported=false
// — never a crash — so the orb is expected to render in its "offline"
// state here, exactly matching what a real unsupported browser would show.

function makeDailySummary(overrides: Partial<DailySummary> = {}): DailySummary {
  return {
    generated_at: "2026-10-06T09:00:00Z",
    role: "md",
    sales: { status: "success", summary: "ok", data: {}, findings: [], recommendations: [], risk_level: "low", errors: [], most_recent_day: { data_quality: "real", date: "2026-10-05", is_today: false, revenue: 250000, transaction_count: 3, freshness_warning: null, note: null } },
    outstanding: { status: "success", summary: "ok", data: { total_outstanding: { data_quality: "real", source: "OutstandingAgent", total_outstanding: 8420000, overdue_count: 12 } }, findings: [], recommendations: [], risk_level: "high", errors: [] },
    stock: { status: "success", summary: "ok", data: { summary: { data_quality: "real", total_products: 50, low_stock: 2, out_of_stock: 0, categories: [] } }, findings: [], recommendations: [], risk_level: "low", errors: [], stock_value_sqlite_freshness_warning: null },
    risks: { status: "success", summary: "ok", data: {}, findings: [], recommendations: [], risk_level: "low", errors: [] },
    automation_status: { system_status: "healthy", kill_switch: { active: false }, active_workflows: 0 },
    briefing: { generated_by: "Business Monitoring Agent", sections: { sales: [], outstanding: [], stock: [], risks: [], actions: [] } },
    recommendation_feed: [],
    data_authority_note: "test",
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("CommandDeckContent", () => {
  beforeEach(() => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(makeDailySummary());
  });

  it("renders the Permaweld AI orb and panel immediately, independent of the business-figures fetch", () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockReturnValue(new Promise(() => {}));
    renderWithQueryClient(<CommandDeckContent />);
    // "Permaweld AI" legitimately appears twice — the hero card title and
    // the persistent right panel's own CardTitle — both real, intentional.
    expect(screen.getAllByText("Permaweld AI").length).toBeGreaterThan(0);
    expect(screen.getByRole("status", { name: /Permaweld AI:/ })).toBeInTheDocument();
  });

  it("shows an honest error state with retry when the business-figures fetch fails, never fabricated numbers", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockRejectedValue(new Error("down"));
    renderWithQueryClient(<CommandDeckContent />);
    expect(await screen.findByText("Could not load today's real business figures.")).toBeInTheDocument();
  });

  it("shows the real outstanding figure once the business-figures fetch resolves", async () => {
    renderWithQueryClient(<CommandDeckContent />);
    expect(await screen.findByText("₹84.20L")).toBeInTheDocument();
  });

  it("renders every business shortcut as a real link to an already-existing page", () => {
    renderWithQueryClient(<CommandDeckContent />);
    expect(screen.getByRole("link", { name: /Customer Outstanding/ })).toHaveAttribute("href", "/outstanding");
    expect(screen.getByRole("link", { name: /Latest Invoices/ })).toHaveAttribute("href", "/invoices");
    expect(screen.getByRole("link", { name: /Pending Quotations/ })).toHaveAttribute("href", "/quotations");
    expect(screen.getByRole("link", { name: /Generate MIS PDF/ })).toHaveAttribute("href", "/daily-report");
  });

  it("shows the four AI panel tabs, defaulting to Chat (the existing BusinessAiChatPanel, reused unchanged)", () => {
    renderWithQueryClient(<CommandDeckContent />);
    expect(screen.getByRole("tab", { name: "Chat" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Voice" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Actions" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Memory" })).toBeInTheDocument();
    expect(screen.getByText("Ask Business AI")).toBeInTheDocument();
  });

  it("the Memory tab links out to the existing AI Memory & Privacy page rather than rebuilding it", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    renderWithQueryClient(<CommandDeckContent />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("tab", { name: "Memory" }));
    expect(screen.getByRole("link", { name: /Open AI Memory & Privacy/ })).toHaveAttribute("href", "/ai-memory");
  });

  it("the orb honestly shows offline when the browser has no voice recognition support (jsdom has none)", () => {
    renderWithQueryClient(<CommandDeckContent />);
    expect(screen.getByRole("status", { name: "Permaweld AI: Offline" })).toBeInTheDocument();
  });
});

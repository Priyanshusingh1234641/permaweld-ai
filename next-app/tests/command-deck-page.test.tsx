import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceStore } from "@/stores/voice-store";
import { CommandDeckContent } from "@/app/(dashboard)/command-deck/page";
import * as dailyIntelligenceApi from "@/lib/api/daily-intelligence";
import * as dailySnapshotApi from "@/lib/api/daily-snapshot";
import type { DailySummary } from "@/types/daily-summary";

// Dashboard 3D/motion redesign — CommandDeckContent reads
// useSearchParams() for the header search bar's ?ask= handoff (see
// app/(dashboard)/dashboard/page.tsx). Empty by default, same established
// pattern tests/invoices-page-default-tab.test.tsx already uses for a
// page that reads a search param but isn't testing it here — a mutable
// variable (not vi.doMock + resetModules, which doesn't reliably
// re-apply to an already-hoisted vi.mock) so the one "?ask=" test below
// can set it before rendering, matching
// tests/voice-assistant-global-hologram.test.tsx's own mockPathname
// convention for the same reason.
let mockSearchParams = new URLSearchParams("");
vi.mock("next/navigation", () => ({
  useSearchParams: () => mockSearchParams,
  // Unify-the-assistant fix — hooks/use-voice-dock-state.ts now reads
  // usePathname() too (this page is in its DEFAULT_OPEN_DOCK_PATHS list).
  usePathname: () => "/command-deck",
}));

// Unify-the-assistant fix — this page no longer stands up its own
// useVoiceConversation()/BusinessAiChatPanel/VoiceConversationPanel; it
// only opens the ONE shared panel (components/voice/voice-assistant.tsx,
// tested on its own — see tests/voice-assistant-*.test.tsx) via
// stores/voice-store.ts's setAssistantOpen/submitTextQuestion. These
// tests cover what THIS page still owns directly: the hero orb/CTA
// wiring into that store, the real business-figures strip, and the
// shortcut links — not the panel's own internals.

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
  useVoiceStore.setState({ assistantOpen: false, pendingTextQuestion: null });
  mockSearchParams = new URLSearchParams("");
});

describe("CommandDeckContent", () => {
  beforeEach(() => {
    useAuthStore.getState().setSession("t", { username: "u", role: "md", name: "MD" });
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(makeDailySummary());
    // UI-match pass — the new bento-grid Command Deck cards also read the
    // existing Daily Snapshot history/comparison endpoints (already
    // md-only, already used elsewhere) for the real sales sparkline and
    // the "vs last snapshot" figure. Mocked here the same way
    // getDailySummary already is, so these tests exercise real component
    // behavior rather than an unmocked network call.
    vi.spyOn(dailySnapshotApi, "listSnapshots").mockResolvedValue({ count: 0, snapshots: [] });
    vi.spyOn(dailySnapshotApi, "getDailyComparison").mockResolvedValue({
      status: "DATA_NOT_AVAILABLE",
      reason: "test",
      latest_snapshot_date: null,
      previous_snapshot_date: null,
      comparisons: {
        outstanding: { status: "DATA_NOT_AVAILABLE" },
        sales: { status: "DATA_NOT_AVAILABLE" },
        low_stock: { status: "DATA_NOT_AVAILABLE" },
        out_of_stock: { status: "DATA_NOT_AVAILABLE" },
      },
    });
  });

  it("renders the Permaweld AI orb immediately, independent of the business-figures fetch", () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockReturnValue(new Promise(() => {}));
    renderWithQueryClient(<CommandDeckContent />);
    expect(screen.getByText("Permaweld AI")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Permaweld AI:/ })).toBeInTheDocument();
  });

  it("shows an honest error state with retry when the business-figures fetch fails, never fabricated numbers", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockRejectedValue(new Error("down"));
    renderWithQueryClient(<CommandDeckContent />);
    expect(await screen.findByText("Could not load today's real business figures.")).toBeInTheDocument();
  });

  it("shows the real outstanding figure once the business-figures fetch resolves", async () => {
    renderWithQueryClient(<CommandDeckContent />);
    // Step 4 — this figure now animates in via CountUp (1.4s duration +
    // 250ms start delay, app/globals.css's --dur-count-up/--delay-count-up)
    // instead of rendering as static text, so the default 1000ms
    // findByText wait is extended to cover the real animation time.
    expect(await screen.findByText("₹84.20L", {}, { timeout: 3000 })).toBeInTheDocument();
  });

  it("renders every business shortcut as a real link to an already-existing page", () => {
    renderWithQueryClient(<CommandDeckContent />);
    expect(screen.getByRole("link", { name: /Customer Outstanding/ })).toHaveAttribute("href", "/outstanding");
    expect(screen.getByRole("link", { name: /Latest Invoices/ })).toHaveAttribute("href", "/invoices");
    expect(screen.getByRole("link", { name: /Pending Quotations/ })).toHaveAttribute("href", "/quotations");
    expect(screen.getByRole("link", { name: /Generate MIS PDF/ })).toHaveAttribute("href", "/daily-report");
  });

  // Unify-the-assistant fix — this page no longer derives the orb's state
  // from a page-local useVoiceConversation() instance at all (that
  // instance is gone); it always renders "stopped" — the real state
  // (listening/thinking/speaking/offline) is owned entirely by the one
  // shared panel now, shown there once it's open.
  it("the orb always renders in its stopped (Idle) state — real conversation state now lives only in the shared panel", () => {
    renderWithQueryClient(<CommandDeckContent />);
    expect(screen.getByRole("button", { name: /Permaweld AI: Idle/ })).toBeInTheDocument();
  });

  it("activating the orb opens the one shared assistant panel (stores/voice-store.ts), never a page-local one", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<CommandDeckContent />);

    expect(useVoiceStore.getState().assistantOpen).toBe(false);
    await user.click(screen.getByRole("button", { name: /Permaweld AI:/ }));
    expect(useVoiceStore.getState().assistantOpen).toBe(true);
  });

  // jsdom's matchMedia polyfill (vitest.setup.ts) always reports
  // matches:false, so isDocked is always false here — the CTA always
  // renders in this test environment, exactly as it would in a real
  // narrow-viewport browser.
  it("shows an 'Open Permaweld AI' CTA when the shared panel isn't already docked here, and it opens the same store flag", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<CommandDeckContent />);

    const cta = screen.getByRole("button", { name: /Open Permaweld AI/ });
    await user.click(cta);
    expect(useVoiceStore.getState().assistantOpen).toBe(true);
  });

  // Unify-the-assistant fix — the ?ask= query param used to be handed
  // straight to a second, page-local BusinessAiChatPanel; it now runs
  // through the exact same submitTextQuestion() bridge the header bar's
  // own "Ask Permaweld AI…" input uses.
  it("a non-empty ?ask= param is submitted through the shared store, opening the panel", () => {
    mockSearchParams = new URLSearchParams("ask=What+is+outstanding");

    renderWithQueryClient(<CommandDeckContent />);

    expect(useVoiceStore.getState().assistantOpen).toBe(true);
    expect(useVoiceStore.getState().pendingTextQuestion).toBe("What is outstanding");
  });

  // JARVIS Workspace upgrade — mandatory PERMAWELD branding, exact
  // spelling, always rendered above the orb regardless of its state.
  it("shows the mandatory PERMAWELD branding above the orb", () => {
    renderWithQueryClient(<CommandDeckContent />);
    expect(screen.getByText("PERMAWELD")).toBeInTheDocument();
    expect(screen.getByText("AI Business Intelligence")).toBeInTheDocument();
  });

  // -------------------------------------------------------------------
  // Audit Findings 1/2 fix — the automation-health indicator must be
  // honest and must never be conflated with anything else on this page.
  // -------------------------------------------------------------------
  it("shows a prominent, distinctly-styled paused state when the Kill Switch is active", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(
      makeDailySummary({ automation_status: { system_status: "healthy", kill_switch: { active: true }, active_workflows: 3 } })
    );
    renderWithQueryClient(<CommandDeckContent />);
    expect(await screen.findByText("⏸ PAUSED — KILL SWITCH ACTIVE")).toBeInTheDocument();
  });

  it("shows RUNNING with the real system health badge when the Kill Switch is inactive", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(
      makeDailySummary({ automation_status: { system_status: "healthy", kill_switch: { active: false }, active_workflows: 2 } })
    );
    renderWithQueryClient(<CommandDeckContent />);
    expect(await screen.findByText("RUNNING")).toBeInTheDocument();
    expect(await screen.findByText("HEALTHY")).toBeInTheDocument();
    expect(await screen.findByText("2 workflows")).toBeInTheDocument();
  });

  it("shows an honest unavailable state when automation_status data is missing — never infers healthy", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(
      makeDailySummary({ automation_status: { status: "DATA_NOT_AVAILABLE" } })
    );
    renderWithQueryClient(<CommandDeckContent />);
    expect(await screen.findByText("STATUS UNAVAILABLE")).toBeInTheDocument();
    expect(screen.queryByText("HEALTHY")).not.toBeInTheDocument();
    expect(screen.queryByText("RUNNING")).not.toBeInTheDocument();
  });
});

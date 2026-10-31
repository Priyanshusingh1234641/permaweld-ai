import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceStore } from "@/stores/voice-store";
import { CommandDeckContent } from "@/app/(dashboard)/command-deck/page";
import * as dailyIntelligenceApi from "@/lib/api/daily-intelligence";
import * as dailySnapshotApi from "@/lib/api/daily-snapshot";
import * as aiChatApi from "@/lib/api/ai-chat";
import type { DailySummary } from "@/types/daily-summary";

// Matches tests/voice-conversation-mode.test.ts's own mock — the voice
// pipeline reused unchanged by this page calls useRouter() internally
// (use-voice-commands.ts, for its deterministic navigation intents).
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  // Phase 90 — both BusinessAiChatPanel and use-voice-commands.ts now also
  // read usePathname() to send screen context.
  usePathname: () => "/command-deck",
  // Dashboard 3D/motion redesign — CommandDeckContent now reads
  // useSearchParams() for the new header search bar's ?ask= handoff (see
  // app/(dashboard)/dashboard/page.tsx). Empty by default, same
  // established pattern tests/invoices-page-default-tab.test.tsx already
  // uses for a page that reads a search param but isn't testing it here.
  useSearchParams: () => new URLSearchParams(""),
}));

// Phase 71 — Command Deck page tests. This page is pure composition of
// already-tested pieces (BusinessAiChatPanel, VoiceConversationPanel,
// VoiceHistory, AiOrb) — these tests check the composition itself
// (renders, shows real data, honest loading/error states, shortcuts are
// real links to real existing pages), not the internals of the reused
// components, which already have their own test coverage elsewhere
// (tests/business-ai-chat-panel.test.tsx; voice-* components are covered
// by voice-conversation-mode.test.ts / voice-feedback-component.test.tsx
// / etc.).
//
// Phase 72 — one integration test below confirms a chat-triggered
// ui_action, once clicked, shows up in THIS page's own Actions tab
// (reused useVoiceStore history, Phase 6) — proving the cross-component
// wiring end-to-end, not just each piece in isolation.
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

  it("renders the Permaweld AI orb and panel immediately, independent of the business-figures fetch", () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockReturnValue(new Promise(() => {}));
    renderWithQueryClient(<CommandDeckContent />);
    // "Permaweld AI" legitimately appears twice — the hero card title and
    // the persistent right panel's own CardTitle — both real, intentional.
    expect(screen.getAllByText("Permaweld AI").length).toBeGreaterThan(0);
    // Mic-activation fix — this page always passes onActivate, so the orb
    // is a real, keyboard-accessible button here (role="status" is only
    // the non-interactive fallback for a caller that omits onActivate —
    // see tests/ai-orb.test.tsx for that contract directly).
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

  it("the orb honestly shows offline when the browser has no voice recognition support (jsdom has none), and the button is disabled rather than silently unclickable", () => {
    renderWithQueryClient(<CommandDeckContent />);
    const orbButton = screen.getByRole("button", { name: "Permaweld AI: Offline" });
    expect(orbButton).toBeInTheDocument();
    expect(orbButton).toBeDisabled();
  });

  // JARVIS Workspace upgrade — mandatory PERMAWELD branding, exact
  // spelling, always rendered above the orb regardless of its state
  // (this test renders with no pending business-figures fetch, i.e. the
  // orb's default "offline" state in jsdom — see the test above).
  it("shows the mandatory PERMAWELD branding above the orb", () => {
    renderWithQueryClient(<CommandDeckContent />);
    expect(screen.getByText("PERMAWELD")).toBeInTheDocument();
    expect(screen.getByText("AI Business Intelligence")).toBeInTheDocument();
  });

  // -------------------------------------------------------------------
  // Phase 72 — a chat-triggered ui_action, once clicked, shows up in this
  // SAME page's own Actions tab (reused useVoiceStore — Phase 6, never a
  // second history store).
  // -------------------------------------------------------------------
  it("a clicked chat ui_action is recorded into the Actions tab history", async () => {
    useVoiceStore.getState().clearHistory();
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue({
      answer: "Sir, ABC Engineers ka profile yeh hai.",
      status: "ok",
      tool_calls: [{ tool_name: "get_customer_360", status: "executed", duration_ms: 100 }],
      model: "claude-sonnet-5",
      input_tokens: 100,
      output_tokens: 20,
      duration_ms: 500,
      request_id: "req-cd-1",
      ui_actions: [{ type: "OPEN_CUSTOMER", parameters: { canonical_customer_id: "cust_1", display_name: "ABC Engineers" }, risk_level: "READ_ONLY" }],
      active_context: null,
    });
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();

    renderWithQueryClient(<CommandDeckContent />);
    await user.type(screen.getByPlaceholderText(/Show me outstanding/), "ABC Engineers profile?");
    await user.click(screen.getByRole("button", { name: /^ask$/i }));

    const link = await screen.findByRole("link", { name: /Open customer: ABC Engineers/ });
    await user.click(link);

    await user.click(screen.getByRole("tab", { name: "Actions" }));
    expect(await screen.findByText(/Open customer: ABC Engineers/)).toBeInTheDocument();
    expect(screen.getByText(/Completed/)).toBeInTheDocument();
  });

  // -------------------------------------------------------------------
  // Audit Findings 1/2 fix — the automation-health indicator must be
  // honest and must never be conflated with the browser's voice-support
  // badge. jsdom has no window.SpeechRecognition, so conversation.isSupported
  // is always false here (asserted elsewhere, e.g. the "Offline" orb test
  // above) — these tests confirm the automation indicator reflects REAL
  // automation_status data regardless, proving the two are independent.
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

  it("the voice-readiness line and the automation-health indicator are independent — real automation data renders even though jsdom reports voice as unsupported", async () => {
    vi.spyOn(dailyIntelligenceApi, "getDailySummary").mockResolvedValue(
      makeDailySummary({ automation_status: { system_status: "degraded", kill_switch: { active: false }, active_workflows: 1 } })
    );
    renderWithQueryClient(<CommandDeckContent />);
    // Voice is honestly reported unsupported in jsdom (no window.SpeechRecognition) ...
    expect(screen.getByText("Voice unavailable in this browser — text chat still works")).toBeInTheDocument();
    // ... yet the automation indicator still shows the real, unrelated automation data.
    expect(await screen.findByText("DEGRADED")).toBeInTheDocument();
    expect(await screen.findByText("RUNNING")).toBeInTheDocument();
  });
});

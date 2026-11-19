"use client";
import { useEffect, useRef } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  Landmark,
  FileText,
  Receipt,
  UserSearch,
  TrendingUp,
  Boxes,
  FileBarChart,
  Sparkles,
  LineChart,
} from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { HealthBadge, Badge } from "@/components/ui/badge";
import { AiOrb } from "@/components/voice/ai-orb";
import { CommandDeckGrid } from "@/components/dashboard/command-deck-grid";
import { useVoiceDockState } from "@/hooks/use-voice-dock-state";
import { useDailySummary } from "@/hooks/use-daily-intelligence";
import { useVoiceStore } from "@/stores/voice-store";
import { useUiStore } from "@/stores/ui-store";
import { useAuthStore } from "@/stores/auth-store";

// Phase 71 — Permaweld AI Jarvis: the new voice-first Command Deck.
// Deliberately additive — does not replace /command-center (the existing
// MD financial daily briefing) or /agents (the existing agent-registry
// "AI Command Center" voice intent's target). This page is pure
// COMPOSITION of already-existing, already-tested pieces: the shortcuts
// below are plain <Link> navigations to pages that already exist in
// nav-config. No new agent, no new backend endpoint, no new approval/
// memory system — see PHASE71_JARVIS_VOICE_BUSINESS_OS_REPORT.md.
//
// Unify-the-assistant fix — this page used to stand up its OWN
// useVoiceConversation() instance for the hero orb, PLUS a right-column
// Card hosting BusinessAiChatPanel ("Chat" tab) and VoiceConversationPanel
// ("Voice" tab, itself calling useVoiceConversation() YET AGAIN) — three
// independent conversation/recognition sessions on one page, on top of
// the fourth the globally-mounted <VoiceAssistant/> (app/(dashboard)/
// layout.tsx) already runs. stores/voice-store.ts's own
// recognitionOwnerId comment documents this exact "up to four instances"
// finding — a lock there only ever treated the SYMPTOM (two real mic
// sessions fighting for the browser's SpeechRecognition). This page now
// has none of its own: the hero orb and the ?ask= param both open and
// feed the SAME one shared panel every other entry point uses (see
// stores/voice-store.ts's submitTextQuestion, and
// hooks/use-voice-dock-state.ts's own default-open-dock list, extended
// here to include this page) — no second conversationId, no second
// history, no second recognition session.
//
// md-only for this first increment (RequireRole allow={["md"]}), matching
// every data source this page's real-figures strip reuses
// (getDailySummary is already md-only — see lib/api/daily-intelligence.ts)
// and the existing financial Command Center's own gate. Broader-role
// access is a stated, deliberate Future Phase item (see the report's
// Known Limitations), not an oversight — every other role already has
// the existing floating VoiceAssistant (mounted globally) for voice/chat.

interface Shortcut {
  label: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
  description: string;
}

// Command Deck redesign — "Insights" and "Forecasting" entry points
// added below (directive requirement: real links to the EXISTING
// /insights and /forecasting pages, same icons nav-config.ts already
// uses for them — never a duplicated or re-derived view of either).
const SHORTCUTS: Shortcut[] = [
  { label: "Today's Summary", href: "/daily-intelligence", icon: FileBarChart, description: "Daily business briefing" },
  { label: "Customer Outstanding", href: "/outstanding", icon: Landmark, description: "Receivables & aging" },
  { label: "Customer Lookup", href: "/customer-lookup", icon: UserSearch, description: "Customer 360 profile" },
  { label: "Sales Trend", href: "/sales-intelligence", icon: TrendingUp, description: "Growth & anomalies" },
  { label: "Low Stock", href: "/stock-intelligence", icon: Boxes, description: "Inventory health" },
  { label: "Business Insights", href: "/insights", icon: Sparkles, description: "Agent-surfaced insights" },
  { label: "Forecasting", href: "/forecasting", icon: LineChart, description: "Revenue & demand outlook" },
  { label: "Pending Quotations", href: "/quotations", icon: FileText, description: "Quotation history" },
  { label: "Latest Invoices", href: "/invoices", icon: Receipt, description: "Invoice records" },
  { label: "Generate MIS PDF", href: "/daily-report", icon: FileBarChart, description: "Daily business report" },
];

// Audit Findings 1/2 fix — a separate, honest automation-health indicator,
// sourced from the automation_status the hero already fetches via
// getDailySummary() (useDailySummary() shares that same query-key cache, so
// this adds zero new network calls). Deliberately independent from
// conversation.isSupported (browser speech-recognition capability) above —
// the two states must never be conflated: "voice input ready" says nothing
// about whether business automation is healthy or paused, and this
// component never infers "healthy" when the data is missing or stale.
function AutomationHealthIndicator() {
  const summary = useDailySummary();
  const automation = summary.isError ? undefined : summary.data?.automation_status;
  const systemStatus = automation?.system_status;
  const killSwitchActive = automation?.kill_switch?.active;
  const activeWorkflows = automation?.active_workflows;
  const isUnavailable =
    !automation ||
    automation.status === "DATA_NOT_AVAILABLE" ||
    (systemStatus === undefined && killSwitchActive === undefined && activeWorkflows === undefined);

  return (
    <div className="flex flex-col items-center gap-1.5 text-xs">
      <p className="font-medium tracking-wide text-muted-foreground">Automation</p>
      {summary.isLoading ? (
        <Badge variant="neutral">CHECKING…</Badge>
      ) : isUnavailable ? (
        <Badge variant="neutral">STATUS UNAVAILABLE</Badge>
      ) : (
        <div className="flex flex-wrap items-center justify-center gap-2">
          <HealthBadge status={systemStatus ?? "unknown"} />
          {killSwitchActive !== undefined && (
            <Badge variant={killSwitchActive ? "danger" : "success"}>
              {killSwitchActive ? "⏸ PAUSED — KILL SWITCH ACTIVE" : "RUNNING"}
            </Badge>
          )}
          {typeof activeWorkflows === "number" && (
            <span className="text-muted-foreground">
              {activeWorkflows} workflow{activeWorkflows === 1 ? "" : "s"}
            </span>
          )}
        </div>
      )}
    </div>
  );
}

function ShortcutGrid() {
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {SHORTCUTS.map((s) => (
        <Link
          key={s.href}
          href={s.href}
          // Visual acceptance audit — hover:shadow-popover was a
          // pre-existing, silent no-op: .shadow-popover is a plain,
          // UNLAYERED CSS class (not a Tailwind utility), and unlayered
          // CSS always beats Tailwind's @layer utilities regardless of
          // specificity (confirmed live via computed style — see
          // metric-card.tsx's full diagnosis). Fixed with the
          // arbitrary-value form plus Tailwind's trailing `!important`
          // modifier.
          className="group flex flex-col items-start gap-2 rounded-[var(--radius-control)] border border-border bg-surface p-3 shadow-card transition-all hover:border-accent hover:bg-accent-soft/40 hover:shadow-[var(--shadow-popover)]!"
        >
          <span className="flex size-9 items-center justify-center rounded-full bg-accent-soft">
            <s.icon className="size-4 text-accent" />
          </span>
          <span className="text-sm font-medium text-foreground">{s.label}</span>
          <span className="text-xs text-muted-foreground">{s.description}</span>
        </Link>
      ))}
    </div>
  );
}

// UI-match pass — the reference's thin icon-only nav rail. Rather than
// changing the app-wide sidebar default (every other page keeps its own
// existing default/behavior — a 20+-item labeled ERP nav collapsed by
// default elsewhere would be a real usability regression the reference
// gives no evidence for), this nudges the ALREADY-EXISTING collapse
// toggle (sidebar.tsx, useUiStore) specifically while Command Deck is
// mounted — the exact same icon-rail + tooltip + avatar affordance a user
// can already reach by hand, same routes, same usability, just the
// default posture on this one page. Never fights a manual re-expand: the
// cleanup only restores the prior state if the sidebar is still collapsed
// (i.e. the user didn't deliberately change it while on this page).
function useCommandDeckIconRail() {
  useEffect(() => {
    const { sidebarCollapsed, toggleSidebar } = useUiStore.getState();
    const wasExpanded = !sidebarCollapsed;
    if (wasExpanded) toggleSidebar();
    return () => {
      if (wasExpanded && useUiStore.getState().sidebarCollapsed) {
        useUiStore.getState().toggleSidebar();
      }
    };
  }, []);
}

function CommandDeckContent() {
  usePageHeader("Command Deck", "Permaweld AI — your business operating system");
  useCommandDeckIconRail();
  const greetingName = useAuthStore((s) => s.user?.name);
  const setAssistantOpen = useVoiceStore((s) => s.setAssistantOpen);
  const submitTextQuestion = useVoiceStore((s) => s.submitTextQuestion);
  const { isDocked } = useVoiceDockState();

  // Unify-the-assistant fix — this used to be read once and passed
  // straight to BusinessAiChatPanel's own initialQuestion prop (a SECOND
  // chat surface this page no longer hosts at all). Now runs through the
  // exact same submitTextQuestion() bridge the header bar's "Ask
  // Permaweld AI…" input uses, landing in the one shared panel/history
  // every entry point shares. Fires at most once per mount (hasAsked
  // ref), same guard shape BusinessAiChatPanel's own hasAutoSubmitted
  // ref used to have.
  const askParam = useSearchParams().get("ask");
  const hasAsked = useRef(false);
  useEffect(() => {
    const trimmed = askParam?.trim();
    if (!trimmed || hasAsked.current) return;
    hasAsked.current = true;
    submitTextQuestion(trimmed);
  }, [askParam, submitTextQuestion]);

  return (
    // Command Deck redesign (UI-match pass) — the ENTIRE AI workspace
    // (hero, business strip, shortcuts, right panel) shares one
    // deliberately fixed identity, independent of the app's light/dark
    // toggle — not just the hero card. This is a single `ai-workspace`
    // class on the outer wrapper: `.ai-workspace` in app/globals.css is a
    // plain class selector (not scoped to <html>), so every shared
    // component already nested below (Card, Tabs, Badge, ErrorState,
    // CardSkeleton, Button, …) automatically renders with the SAME
    // --background/--surface/--foreground/--accent values via ordinary
    // CSS custom-property cascade — zero changes to any of those
    // components themselves, and the app's own light/dark toggle keeps
    // working normally for every OTHER page. The page header above this
    // (outside this component) intentionally stays theme-reactive,
    // matching the rest of the dashboard chrome.
    <div className="ai-workspace">
      {/* UI-match pass — the reference's personalized greeting header
          ("Hey, Codexr!"), adapted to a real, authenticated name rather
          than a fabricated one. Omitted entirely if the name hasn't
          loaded yet — never a placeholder greeting. */}
      {greetingName && (
        <div className="mb-4">
          <h2 className="font-display text-xl font-semibold text-foreground">Hello, {greetingName}</h2>
          <p className="text-sm text-muted-foreground">Here&apos;s what&apos;s happening with your business today.</p>
        </div>
      )}
      {/* Unify-the-assistant fix — single column now (was
          lg:grid-cols-[1fr_360px], reserving its own right column for a
          Card this page no longer renders). The shared JARVIS panel
          reserves its own gutter globally (DashboardMain, driven by
          hooks/use-voice-dock-state.ts) once docked — a second,
          page-local reservation here would double up. */}
      <div className="space-y-6">
        {/* Hero card — plain ambient ai-workspace tokens (white glass
            card), matching the reference's light bento-card look rather
            than the previous fixed dark/gold gradient. */}
        <Card className="overflow-hidden border-accent/30 bg-surface">
          <CardContent className="flex flex-col items-center gap-4 p-8 text-center sm:p-12">
            {/* Mandatory PERMAWELD branding — exact spelling, always
                visible regardless of the shared panel's own state, never
                obstructing the orb below it. No official logo asset
                exists in this repository today (none under
                next-app/public, confirmed before writing this) — clean
                text branding per the directive's own fallback
                instruction, to be swapped for the real asset once provided. */}
            <div>
              <p className="font-display text-2xl font-bold tracking-[0.2em] text-accent sm:text-4xl">PERMAWELD</p>
              <p className="mt-1 text-[10px] font-medium tracking-[0.35em] text-muted-foreground sm:text-xs">
                AI Business Intelligence
              </p>
            </div>

            {/* Unify-the-assistant fix — opens the one shared panel
                (components/voice/voice-assistant.tsx) instead of driving
                a second, page-local useVoiceConversation() instance. Once
                open, hooks/use-voice-dock-state.ts's default-open-dock
                list (extended to include /command-deck) means it docks
                right here on wide screens exactly as before — just with
                zero duplicate conversation/recognition state behind it. */}
            <AiOrb state="stopped" onActivate={() => setAssistantOpen(true)} />

            <div>
              <p className="font-display text-lg font-semibold text-foreground">Permaweld AI</p>
              <p className="text-sm text-muted-foreground">Tap the orb, or ask in the panel — voice and text both work.</p>
            </div>

            {/* Audit Findings 1/2 fix — rendered as its own block, never
                merged into the voice-readiness text above: the two must
                stay visibly and logically independent. */}
            <AutomationHealthIndicator />

            {/* Unify-the-assistant fix — a real, honest CTA only when the
                shared panel ISN'T already visible docked alongside this
                content (narrow viewports, or a wide one where the panel
                was explicitly closed) — never a second copy of the panel
                itself, never shown redundantly once it's already on screen. */}
            {!isDocked && (
              <Button variant="outline" onClick={() => setAssistantOpen(true)}>
                <Sparkles className="mr-1.5 size-3.5" /> Open Permaweld AI
              </Button>
            )}
          </CardContent>
        </Card>

        <section className="space-y-3">
          <h2 className="font-display text-sm font-semibold text-foreground">Today&apos;s Business</h2>
          <CommandDeckGrid />
        </section>

        <section className="space-y-3">
          <h2 className="font-display text-sm font-semibold text-foreground">Quick Access</h2>
          <ShortcutGrid />
        </section>
      </div>
    </div>
  );
}

export default function CommandDeckPage() {
  return (
    <RequireRole allow={["md"]}>
      <CommandDeckContent />
    </RequireRole>
  );
}

export { CommandDeckContent };

"use client";
import { useEffect } from "react";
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
  Brain,
  Sparkles,
  LineChart,
} from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { HealthBadge, Badge } from "@/components/ui/badge";
import { AiOrb, deriveOrbState } from "@/components/voice/ai-orb";
import { CommandDeckGrid } from "@/components/dashboard/command-deck-grid";
import { BusinessAiChatPanel } from "@/components/dashboard/business-ai-chat-panel";
import { VoiceConversationPanel } from "@/components/voice/voice-conversation-panel";
import { VoiceHistory } from "@/components/voice/voice-history";
import { useVoiceConversation } from "@/hooks/use-voice-conversation";
import { useDailySummary } from "@/hooks/use-daily-intelligence";
import { useVoiceStore } from "@/stores/voice-store";
import { useUiStore } from "@/stores/ui-store";
import { useAuthStore } from "@/stores/auth-store";

// Phase 71 — Permaweld AI Jarvis: the new voice-first Command Deck.
// Deliberately additive — does not replace /command-center (the existing
// MD financial daily briefing) or /agents (the existing agent-registry
// "AI Command Center" voice intent's target). This page is pure
// COMPOSITION of already-existing, already-tested pieces: the central
// orb is a new presentational component driven entirely by the EXISTING
// useVoiceConversation() state machine (Phase 62); the right panel reuses
// BusinessAiChatPanel (Phase 42), VoiceConversationPanel (Phase 62), and
// VoiceHistory + useVoiceStore (Phase 6) UNCHANGED; the shortcuts below
// are plain <Link> navigations to pages that already exist in nav-config.
// No new agent, no new backend endpoint, no new approval/memory system —
// see PHASE71_JARVIS_VOICE_BUSINESS_OS_REPORT.md.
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
      <p className="font-medium uppercase tracking-wide text-muted-foreground">Automation</p>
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
  // Dashboard 3D/motion redesign — the new dashboard header search bar
  // links here as /command-deck?ask=<question>; read once, passed straight
  // through to BusinessAiChatPanel's own existing initialQuestion prop.
  const askParam = useSearchParams().get("ask") ?? undefined;
  const conversation = useVoiceConversation();
  const history = useVoiceStore((s) => s.history);
  const orbState = deriveOrbState({
    isSupported: conversation.isSupported,
    conversationState: conversation.conversationState,
    errorMessage: conversation.errorMessage,
  });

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
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_360px]">
        {/* Center — Business Command Deck */}
        <div className="space-y-6">
          {/* Hero card — plain ambient ai-workspace tokens (white glass
              card), matching the reference's light bento-card look rather
              than the previous fixed dark/gold gradient. */}
          <Card className="overflow-hidden border-accent/30 bg-surface">
            <CardContent className="flex flex-col items-center gap-4 p-8 text-center sm:p-12">
              {/* Mandatory PERMAWELD branding — exact spelling, always
                  visible across every orb state (idle/listening/thinking/
                  speaking/etc.), never obstructing the orb below it. No
                  official logo asset exists in this repository today (none
                  under next-app/public, confirmed before writing this) —
                  clean text branding per the directive's own fallback
                  instruction, to be swapped for the real asset once provided. */}
              <div>
                <p className="font-display text-2xl font-bold tracking-[0.2em] text-accent sm:text-4xl">PERMAWELD</p>
                <p className="mt-1 text-[10px] font-medium uppercase tracking-[0.35em] text-muted-foreground sm:text-xs">
                  AI Business Intelligence
                </p>
              </div>

              {/* Mic-activation fix — clicking/activating the orb while
                  idle starts the SAME existing continuous-conversation
                  pipeline the "Start Continuous Conversation" button in
                  the Voice tab already uses (conversation.startConversation,
                  hooks/use-voice-conversation.ts) — reused directly, not a
                  second recognition path, and the only one that correctly
                  drives this page's own `conversation.conversationState`
                  (so the orb itself visually reflects listening/
                  processing/speaking afterward, not just at the click). */}
              <AiOrb state={orbState} onActivate={conversation.startConversation} />

              <div>
                <p className="font-display text-lg font-semibold text-foreground">Permaweld AI</p>
                <p className="text-sm text-muted-foreground">
                  {conversation.isSupported ? "Voice input ready — text chat also available" : "Voice unavailable in this browser — text chat still works"}
                </p>
              </div>

              {/* Audit Findings 1/2 fix — rendered as its own block, never
                  merged into the voice-readiness text above: the two must
                  stay visibly and logically independent. */}
              <AutomationHealthIndicator />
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

        {/* Right — persistent Permaweld AI panel. Local accent-on-active-tab
            override only (className on these specific instances) — the
            shared Tabs/TabsTrigger primitives in components/ui/tabs.tsx are
            used across many other pages and are deliberately left
            untouched. */}
        <Card className="h-fit border-t-2 border-t-accent/60">
          <CardHeader>
            <CardTitle className="flex items-center gap-1.5">
              <Sparkles className="size-4 text-accent" />
              Permaweld AI
            </CardTitle>
            <CardDescription>{conversation.isSupported ? "Voice Input Ready" : "Text chat only"}</CardDescription>
          </CardHeader>
          <CardContent>
            <Tabs defaultValue="chat">
              <TabsList className="w-full">
                <TabsTrigger value="chat" className="flex-1 data-[state=active]:text-accent">
                  Chat
                </TabsTrigger>
                <TabsTrigger value="voice" className="flex-1 data-[state=active]:text-accent">
                  Voice
                </TabsTrigger>
                <TabsTrigger value="actions" className="flex-1 data-[state=active]:text-accent">
                  Actions
                </TabsTrigger>
                <TabsTrigger value="memory" className="flex-1 data-[state=active]:text-accent">
                  Memory
                </TabsTrigger>
              </TabsList>
              <TabsContent value="chat">
                <BusinessAiChatPanel initialQuestion={askParam} />
              </TabsContent>
              <TabsContent value="voice">
                <VoiceConversationPanel />
              </TabsContent>
              <TabsContent value="actions">
                <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Command History (this session)</p>
                <VoiceHistory history={history} />
              </TabsContent>
              <TabsContent value="memory">
                <div className="space-y-2 rounded-[var(--radius-control)] border border-border bg-surface-muted/40 p-4">
                  <div className="flex items-center gap-2">
                    <Brain className="size-4 text-muted-foreground" />
                    <p className="text-sm font-medium text-foreground">AI Memory & Privacy</p>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Manage conversation memory consent, saved preferences, and deletion from the dedicated AI Memory page.
                  </p>
                  <Link href="/ai-memory" className="text-xs font-medium text-primary hover:underline">
                    Open AI Memory &amp; Privacy →
                  </Link>
                </div>
              </TabsContent>
            </Tabs>
          </CardContent>
        </Card>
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

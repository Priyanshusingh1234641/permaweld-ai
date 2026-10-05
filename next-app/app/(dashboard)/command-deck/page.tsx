"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Landmark,
  IndianRupee,
  PackageX,
  FileText,
  Receipt,
  UserSearch,
  TrendingUp,
  Boxes,
  FileBarChart,
  Brain,
} from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { SourceBadge } from "@/components/ui/badge";
import { AiOrb, type AiOrbState } from "@/components/command-deck/ai-orb";
import { BusinessAiChatPanel } from "@/components/dashboard/business-ai-chat-panel";
import { VoiceConversationPanel } from "@/components/voice/voice-conversation-panel";
import { VoiceHistory } from "@/components/voice/voice-history";
import { useVoiceConversation } from "@/hooks/use-voice-conversation";
import { useVoiceStore } from "@/stores/voice-store";
import { getDailySummary } from "@/lib/api/daily-intelligence";
import { formatCompactInr, formatNumber, formatRelativeTime } from "@/lib/utils/format";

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

const SHORTCUTS: Shortcut[] = [
  { label: "Today's Summary", href: "/daily-intelligence", icon: FileBarChart, description: "Daily business briefing" },
  { label: "Customer Outstanding", href: "/outstanding", icon: Landmark, description: "Receivables & aging" },
  { label: "Customer Lookup", href: "/customer-lookup", icon: UserSearch, description: "Customer 360 profile" },
  { label: "Sales Trend", href: "/sales-intelligence", icon: TrendingUp, description: "Growth & anomalies" },
  { label: "Low Stock", href: "/stock-intelligence", icon: Boxes, description: "Inventory health" },
  { label: "Pending Quotations", href: "/quotations", icon: FileText, description: "Quotation history" },
  { label: "Latest Invoices", href: "/invoices", icon: Receipt, description: "Invoice records" },
  { label: "Generate MIS PDF", href: "/daily-report", icon: FileBarChart, description: "Daily business report" },
];

function conversationStateToOrbState(isSupported: boolean, conversationState: ReturnType<typeof useVoiceConversation>["conversationState"]): AiOrbState {
  if (!isSupported) return "offline";
  return conversationState;
}

function TodaysBusinessStrip() {
  const summary = useQuery({ queryKey: ["daily-summary"], queryFn: getDailySummary, staleTime: 5 * 60_000 });

  if (summary.isLoading) {
    return (
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {Array.from({ length: 3 }).map((_, i) => (
          <CardSkeleton key={i} />
        ))}
      </div>
    );
  }

  if (summary.isError || !summary.data) {
    return <ErrorState description="Could not load today's real business figures." onRetry={() => summary.refetch()} />;
  }

  const s = summary.data;
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
      <Card>
        <CardContent className="flex items-center justify-between p-4">
          <div>
            <p className="text-xs uppercase tracking-wide text-muted-foreground">Outstanding</p>
            <p className="mt-1 text-xl font-semibold text-foreground">{formatCompactInr(s.outstanding.data.total_outstanding?.total_outstanding)}</p>
          </div>
          <Landmark className="size-6 text-muted-foreground" />
        </CardContent>
      </Card>
      <Card>
        <CardContent className="flex items-center justify-between p-4">
          <div>
            <p className="text-xs uppercase tracking-wide text-muted-foreground">
              {s.sales.most_recent_day.is_today ? "Today's Sales" : "Most Recent Sales"}
            </p>
            <p className="mt-1 text-xl font-semibold text-foreground">{formatCompactInr(s.sales.most_recent_day.revenue)}</p>
          </div>
          <IndianRupee className="size-6 text-muted-foreground" />
        </CardContent>
      </Card>
      <Card>
        <CardContent className="flex items-center justify-between p-4">
          <div>
            <p className="text-xs uppercase tracking-wide text-muted-foreground">Out of Stock</p>
            <p className="mt-1 text-xl font-semibold text-foreground">{formatNumber(s.stock.data.summary?.out_of_stock)}</p>
          </div>
          <PackageX className="size-6 text-muted-foreground" />
        </CardContent>
      </Card>
      <p className="col-span-full flex items-center gap-2 text-xs text-muted-foreground">
        <SourceBadge kind="REAL" /> Live figures, generated {formatRelativeTime(s.generated_at)}.
      </p>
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
          className="group flex flex-col items-start gap-2 rounded-[var(--radius-control)] border border-border bg-surface p-3 shadow-card transition-colors hover:border-accent hover:bg-accent-soft/40"
        >
          <s.icon className="size-5 text-accent" />
          <span className="text-sm font-medium text-foreground">{s.label}</span>
          <span className="text-xs text-muted-foreground">{s.description}</span>
        </Link>
      ))}
    </div>
  );
}

function CommandDeckContent() {
  usePageHeader("Command Deck", "Permaweld AI — your business operating system");
  const conversation = useVoiceConversation();
  const history = useVoiceStore((s) => s.history);
  const orbState = conversationStateToOrbState(conversation.isSupported, conversation.conversationState);

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_360px]">
      {/* Center — Business Command Deck */}
      <div className="space-y-6">
        <Card className="overflow-hidden border-border-strong bg-gradient-to-br from-surface to-surface-muted">
          <CardContent className="flex flex-col items-center gap-3 p-8 text-center">
            <AiOrb state={orbState} />
            <div>
              <p className="font-display text-lg font-semibold text-foreground">Permaweld AI</p>
              <p className="text-sm text-muted-foreground">
                {conversation.isSupported ? "Online · Ready for voice or text" : "Voice unavailable in this browser — text chat still works"}
              </p>
            </div>
          </CardContent>
        </Card>

        <TodaysBusinessStrip />

        <section className="space-y-3">
          <h2 className="font-display text-sm font-semibold text-foreground">Quick Access</h2>
          <ShortcutGrid />
        </section>
      </div>

      {/* Right — persistent Permaweld AI panel */}
      <Card className="h-fit">
        <CardHeader>
          <CardTitle>Permaweld AI</CardTitle>
          <CardDescription>{conversation.isSupported ? "Online / Ready" : "Text chat only"}</CardDescription>
        </CardHeader>
        <CardContent>
          <Tabs defaultValue="chat">
            <TabsList className="w-full">
              <TabsTrigger value="chat" className="flex-1">
                Chat
              </TabsTrigger>
              <TabsTrigger value="voice" className="flex-1">
                Voice
              </TabsTrigger>
              <TabsTrigger value="actions" className="flex-1">
                Actions
              </TabsTrigger>
              <TabsTrigger value="memory" className="flex-1">
                Memory
              </TabsTrigger>
            </TabsList>
            <TabsContent value="chat">
              <BusinessAiChatPanel />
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

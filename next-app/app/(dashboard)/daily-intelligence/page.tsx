"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { INTELLIGENCE_ROLES } from "@/lib/domain/roles";
import { DailyBriefingTab } from "@/components/daily-intelligence/daily-briefing-tab";
import { DollarIntelligenceTab } from "@/components/daily-intelligence/dollar-intelligence-tab";

// Port of web/src/pages/CommandCenter.tsx. Named "Daily Intelligence"
// per your explicit naming rule — "AI Command Center" is reserved for the
// unrelated Agent Core registry/health page at /agents. Backend gate:
// requireRole("md") on server/src/routes/commandCenter.routes.ts.
//
// Phase 17 — this tab was labeled "Daily Briefing", identical to the
// deterministic, template-composed section on Main Dashboard and Command
// Center (same label, same wording, but a genuinely different generation
// mechanism: this tab's content is agents/orchestrator.py's free-text
// `ai_summary` field — a real Claude call — while the other two only ever
// recombine numbers already present in an already-dispatched agent
// result). Renamed to "AI Briefing" to make that distinction visible in
// the label itself, matching this project's existing convention of always
// disclosing when a figure is AI-composed rather than deterministic (see
// the REAL/STALE SourceBadge used throughout Outstanding/Stock). The
// Dashboard and Command Center sections are unchanged — they keep "Daily
// Briefing," since they show the same deterministic data as each other.
function DailyIntelligenceContent() {
  usePageHeader("Daily Intelligence", "AI-generated daily briefing and dollar-rate intelligence, powered by multi-agent analysis");

  return (
    // UI-match pass (app-wide rollout, batch 9) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; both tabs' logic is untouched.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <Tabs defaultValue="briefing">
        <TabsList>
          <TabsTrigger value="briefing">AI Briefing</TabsTrigger>
          <TabsTrigger value="dollar">Dollar Intelligence</TabsTrigger>
        </TabsList>
        <TabsContent value="briefing">
          <DailyBriefingTab />
        </TabsContent>
        <TabsContent value="dollar">
          <DollarIntelligenceTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function DailyIntelligencePage() {
  return (
    <RequireRole allow={INTELLIGENCE_ROLES}>
      <DailyIntelligenceContent />
    </RequireRole>
  );
}

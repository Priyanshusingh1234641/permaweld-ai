"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { TALLY_ROLES } from "@/lib/domain/roles";
import { TallyOverviewTab } from "@/components/tally/overview-tab";
import { TallySalesTab } from "@/components/tally/sales-tab";
import { TallyStockTab } from "@/components/tally/stock-tab";
import { TallyOutstandingTab } from "@/components/tally/outstanding-tab";
import { TallyPurchasesTab } from "@/components/tally/purchases-tab";
import { TallyAnalyticsTab } from "@/components/tally/analytics-tab";
import { TallyAiChatTab } from "@/components/tally/ai-chat-tab";

// Port of web/src/pages/Tally.tsx ("Live Tally" in the approved nav) —
// md-only (server/src/routes/tally.routes.ts). All 7 tabs migrated, all
// backed by real, unmodified Tally endpoints — no fabricated report.
function TallyContent() {
  usePageHeader("Live Tally", "Live business analytics from Tally exports");

  return (
    // UI-match pass (app-wide sweep, batch 12) — same `.ai-workspace`
    // token scope as the other pages. The Sales tab's two chart fills
    // were switched from the hardcoded CHART_PRIMARY/CHART_SECONDARY hex
    // constants to var(--accent)/var(--primary), same fix as earlier
    // batches. Every other tab's data and the AI Chat tab's own pipeline
    // are untouched.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="sales">Sales</TabsTrigger>
          <TabsTrigger value="stock">Stock</TabsTrigger>
          <TabsTrigger value="outstanding">Outstanding</TabsTrigger>
          <TabsTrigger value="purchases">Purchases</TabsTrigger>
          <TabsTrigger value="analytics">Analytics</TabsTrigger>
          <TabsTrigger value="ai">AI Chat</TabsTrigger>
        </TabsList>
        <TabsContent value="overview">
          <TallyOverviewTab />
        </TabsContent>
        <TabsContent value="sales">
          <TallySalesTab />
        </TabsContent>
        <TabsContent value="stock">
          <TallyStockTab />
        </TabsContent>
        <TabsContent value="outstanding">
          <TallyOutstandingTab />
        </TabsContent>
        <TabsContent value="purchases">
          <TallyPurchasesTab />
        </TabsContent>
        <TabsContent value="analytics">
          <TallyAnalyticsTab />
        </TabsContent>
        <TabsContent value="ai">
          <TallyAiChatTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function TallyPage() {
  return (
    <RequireRole allow={TALLY_ROLES}>
      <TallyContent />
    </RequireRole>
  );
}

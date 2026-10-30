"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { INTELLIGENCE_ROLES } from "@/lib/domain/roles";
import { RevenueTab } from "@/components/forecasting/revenue-tab";
import { DemandTab } from "@/components/forecasting/demand-tab";
import { RisksTab } from "@/components/forecasting/risks-tab";
import { useAiForecastSummaryMutation } from "@/hooks/use-forecasting";

// Port of web/src/pages/Forecasting.tsx — md-only
// (server/src/routes/forecasting.routes.ts). Adds an on-demand "Get AI
// Summary" button surfacing the real GET /api/forecasting/ai-summary
// endpoint the legacy page never called (a genuine Claude call, ~30s,
// never auto-fired).
function ForecastingContent() {
  usePageHeader("Forecasting", "Revenue trend, SKU demand, and business risk analysis");
  const summary = useAiForecastSummaryMutation();

  return (
    // UI-match pass (app-wide sweep, batch 14) — same `.ai-workspace`
    // token scope as the other pages. Revenue tab's chart fill switched
    // from CHART_PRIMARY to var(--accent), same fix as earlier batches.
    // The AI strategic summary mutation is untouched.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <Tabs defaultValue="revenue">
        <TabsList>
          <TabsTrigger value="revenue">Revenue Forecast</TabsTrigger>
          <TabsTrigger value="demand">Stock Demand</TabsTrigger>
          <TabsTrigger value="risks">Business Risks</TabsTrigger>
        </TabsList>
        <TabsContent value="revenue">
          <RevenueTab />
        </TabsContent>
        <TabsContent value="demand">
          <DemandTab />
        </TabsContent>
        <TabsContent value="risks">
          <RisksTab />
        </TabsContent>

        <div className="mt-6 border-t border-border pt-6">
          <Button variant="outline" onClick={() => summary.mutate()} disabled={summary.isPending}>
            {summary.isPending ? "Asking AI (≈30s)…" : "Get AI Strategic Summary"}
          </Button>
          {summary.data && (
            <p className="mt-3 max-w-3xl whitespace-pre-wrap rounded-[var(--radius-control)] border border-border bg-surface-muted p-4 text-sm text-foreground">
              {summary.data.summary}
            </p>
          )}
          {summary.isError && <p className="mt-2 text-sm text-danger">Could not generate a summary — try again.</p>}
        </div>
      </Tabs>
    </div>
  );
}

export default function ForecastingPage() {
  return (
    <RequireRole allow={INTELLIGENCE_ROLES}>
      <ForecastingContent />
    </RequireRole>
  );
}

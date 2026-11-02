"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { INTELLIGENCE_ROLES } from "@/lib/domain/roles";
import { useSalesYears } from "@/hooks/use-sales";
import { YearComparisonTab } from "@/components/analytics/year-comparison-tab";
import { GrowthTab } from "@/components/analytics/growth-tab";
import { SeasonalTab } from "@/components/analytics/seasonal-tab";

// Port of web/src/pages/Analytics.tsx — md-only
// (server/src/routes/analytics.routes.ts). All 3 tabs read the same real
// Excel-based sales register as the already-migrated Sales page
// (reuses useSalesYears from Batch 2, not a duplicate years lookup).
function AnalyticsContent() {
  usePageHeader("Analytics", "Year comparison, growth trends, and seasonal patterns");
  const years = useSalesYears();

  if (years.isLoading) return <CardSkeleton variant="shimmer" />;
  if (years.isError || !years.data) return <ErrorState description="Could not load fiscal years." onRetry={() => years.refetch()} />;

  return (
    // UI-match pass (app-wide rollout, batch 4) — same `.ai-workspace`
    // token scope as the other named pages. All three tabs' charts were
    // switched from the hardcoded CHART_PRIMARY/CHART_GRID hex constants
    // to var(--accent)/var(--border) (same fix already verified on
    // components/charts/revenue-trend-chart.tsx) so they re-theme under
    // this scope too. categoricalColor's 10-color palette is left
    // untouched — out of scope, not a single accent/border swap.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <Tabs defaultValue="year">
        <TabsList>
          <TabsTrigger value="year">Year Comparison</TabsTrigger>
          <TabsTrigger value="growth">Growth Dashboard</TabsTrigger>
          <TabsTrigger value="seasonal">Seasonal Trends</TabsTrigger>
        </TabsList>
        <TabsContent value="year">
          <YearComparisonTab years={years.data.years} />
        </TabsContent>
        <TabsContent value="growth">
          <GrowthTab years={years.data.years} />
        </TabsContent>
        <TabsContent value="seasonal">
          <SeasonalTab years={years.data.years} />
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function AnalyticsPage() {
  return (
    <RequireRole allow={INTELLIGENCE_ROLES}>
      <AnalyticsContent />
    </RequireRole>
  );
}

"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { DataTable } from "@/components/shared/data-table";
import { MetricCard } from "@/components/dashboard/metric-card";
import { Button } from "@/components/ui/button";
import { SourceBadge } from "@/components/ui/badge";
import { INTELLIGENCE_ROLES } from "@/lib/domain/roles";
import { useQuarterValidationReport, useAiQuarterValidationMutation } from "@/hooks/use-quarter-validation";
import { formatCompactInr, formatNumber } from "@/lib/utils/format";

// Port of web/src/pages/QuarterValidation.tsx — md-only
// (server/src/routes/quarterValidation.routes.ts).
//
// BUG FOUND AND FIXED this batch: the backend's "current quarter" filter
// matched by quarter LABEL only, ignoring year — since the source table
// (data/permaweld.db's `sales`, FY2022-23 only) happens to have a "Q2"
// row from 2022, the old code silently presented 2022's Q2 figures as
// 2026's "current quarter." Fixed at the source (quarter_validation.py);
// current_revenue/current_orders now honestly show 0 — labeled here as
// DATA NOT AVAILABLE rather than "revenue is zero" — when no real
// current-year row exists.
function QuarterValidationContent() {
  usePageHeader("Quarter Validation", "Current-quarter performance vs. historical quarterly trend");
  const { data, isLoading, isError, refetch } = useQuarterValidationReport();
  const aiValidation = useAiQuarterValidationMutation();

  if (isLoading) return <SectionSkeleton rows={5} />;
  if (isError || !data) return <ErrorState description="Could not load the quarter validation report." onRetry={() => refetch()} />;

  const hasCurrentData = data.current_revenue > 0 || data.current_orders > 0;

  return (
    // UI-match pass (app-wide sweep, batch 13) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // the AI validation mutation and Phase quarter-filter fix above are
    // untouched.
    <div className="ai-workspace space-y-6 rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <p className="text-sm text-muted-foreground">
        {data.quarter} — {data.period}
      </p>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {hasCurrentData ? (
          <>
            <MetricCard label="Current Quarter Revenue" value={formatCompactInr(data.current_revenue)} tone="success" />
            <MetricCard label="Current Quarter Orders" value={formatNumber(data.current_orders)} />
          </>
        ) : (
          <div className="sm:col-span-2 flex items-start gap-2 rounded-[var(--radius-control)] border border-warning/40 bg-warning-soft p-4">
            <SourceBadge kind="DATA NOT AVAILABLE" />
            <p className="text-xs text-foreground/80">
              No sales rows exist for the real current quarter ({data.period}) in this data source
              (data/permaweld.db&apos;s `sales` table only contains FY2022-23 data) — shown honestly as unavailable
              rather than reusing a prior year&apos;s figures.
            </p>
          </div>
        )}
      </div>

      {data.quarterly_data.length > 0 && (
        <div>
          <div className="mb-2 flex items-center gap-2">
            <h3 className="font-display text-sm font-semibold text-foreground">Quarterly Sales Trend</h3>
            <SourceBadge kind="STALE" />
          </div>
          <DataTable rows={data.quarterly_data} emptyLabel="No quarterly trend data available." />
        </div>
      )}

      {data.top_customers.length === 0 && data.customer_movement.length === 0 && (
        <p className="text-sm text-muted-foreground">No data yet for the current quarter.</p>
      )}

      <div>
        <Button onClick={() => aiValidation.mutate()} disabled={aiValidation.isPending}>
          {aiValidation.isPending ? "Analyzing (≈30s)…" : "Get AI Validation"}
        </Button>
        {aiValidation.isError && <p className="mt-2 text-sm text-danger">Could not generate a validation — try again.</p>}
        {aiValidation.data && (
          <div className="mt-4 whitespace-pre-wrap rounded-[var(--radius-card)] border border-border bg-surface p-5 text-sm leading-relaxed text-foreground">
            {aiValidation.data.validation}
          </div>
        )}
      </div>
    </div>
  );
}

export default function QuarterValidationPage() {
  return (
    <RequireRole allow={INTELLIGENCE_ROLES}>
      <QuarterValidationContent />
    </RequireRole>
  );
}

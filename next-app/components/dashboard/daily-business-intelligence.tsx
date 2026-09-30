"use client";
import { Sunrise } from "lucide-react";
import { useDailySummary } from "@/hooks/use-daily-intelligence";
import { useDailyComparison } from "@/hooks/use-daily-snapshot";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { MetricCard } from "@/components/dashboard/metric-card";
import { MetricComparisonTile } from "@/components/dashboard/metric-comparison-tile";
import { SourceBadge } from "@/components/ui/badge";
import { formatCompactInr, formatLongDate, formatNumber, formatRelativeTime } from "@/lib/utils/format";

// Smart Features Phase 1 — Daily Business Intelligence. Renders the
// composed output of fastapi_service's new /agent-core-test/daily-summary
// endpoint (4 already-verified agent_core agents; see
// SMART_PHASE1_IMPLEMENTATION_REPORT.md). Deliberately ONE card, not five —
// the dashboard already has its own KPI row, chart, Automation Status,
// Critical AI Insights, Approval Queue, and Recent Activity cards, so this
// stays compact rather than repeating any of them (automation_status is
// fetched by the backend but intentionally not re-rendered here, since the
// dashboard's own Automation Status card already covers it).
function BriefingSection({ title, lines }: { title: string; lines: string[] }) {
  return (
    <div className="rounded-[var(--radius-control)] border border-border bg-surface-muted/40 p-3">
      <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{title}</p>
      <ul className="mt-1.5 space-y-1">
        {lines.map((line, i) => (
          <li key={i} className="text-sm text-foreground">
            {line}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function DailyBusinessIntelligenceCard() {
  const summary = useDailySummary();
  const comparison = useDailyComparison();

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between space-y-0">
        <div>
          <CardTitle className="flex items-center gap-2">
            <Sunrise className="size-4 text-muted-foreground" />
            Daily Business Intelligence
          </CardTitle>
          <CardDescription>
            Composed from OutstandingAgent, InventoryAgent, SalesIntelligenceAgent, and Business Monitoring — read-only, real
            data only.
          </CardDescription>
        </div>
        {summary.data && (
          <p className="whitespace-nowrap text-xs text-muted-foreground">Generated {formatRelativeTime(summary.data.generated_at)}</p>
        )}
      </CardHeader>
      <CardContent>
        {summary.isLoading && <CardSkeleton />}

        {summary.isError && (
          <ErrorState description="Could not load Daily Business Intelligence from the backend." onRetry={() => summary.refetch()} />
        )}

        {summary.data && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <MetricCard
                label="Total Outstanding"
                value={formatCompactInr(summary.data.outstanding.data.total_outstanding?.total_outstanding)}
                hint="Authoritative source"
              />
              <MetricCard
                label={summary.data.sales.most_recent_day.is_today ? "Today's Sales" : "Most Recent Sales"}
                value={formatCompactInr(summary.data.sales.most_recent_day.revenue)}
                hint={summary.data.sales.most_recent_day.date ?? undefined}
              />
              <MetricCard
                label="Low Stock"
                value={formatNumber(summary.data.stock.data.summary?.low_stock)}
                tone={summary.data.stock.data.summary?.low_stock ? "warning" : "success"}
              />
              <MetricCard
                label="Out of Stock"
                value={formatNumber(summary.data.stock.data.summary?.out_of_stock)}
                tone={summary.data.stock.data.summary?.out_of_stock ? "danger" : "success"}
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <SourceBadge kind="REAL" />
              <span className="text-xs text-muted-foreground">Outstanding, sales, and stock counts above are live figures.</span>
              {summary.data.stock.stock_value_sqlite_freshness_warning && (
                <>
                  <SourceBadge kind="STALE" />
                  <span className="text-xs text-muted-foreground">{summary.data.stock.stock_value_sqlite_freshness_warning}</span>
                </>
              )}
            </div>
            {summary.data.sales.most_recent_day.note && (
              <p className="text-xs text-muted-foreground">{summary.data.sales.most_recent_day.note}</p>
            )}

            <div>
              <p className="mb-2 text-sm font-semibold text-foreground">Good Morning — Daily Briefing</p>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <BriefingSection title="Sales" lines={summary.data.briefing.sections.sales} />
                <BriefingSection title="Outstanding" lines={summary.data.briefing.sections.outstanding} />
                <BriefingSection title="Stock" lines={summary.data.briefing.sections.stock} />
                <BriefingSection title="Risks" lines={summary.data.briefing.sections.risks} />
              </div>
              <div className="mt-3">
                <BriefingSection title="Important Actions" lines={summary.data.briefing.sections.actions} />
              </div>
            </div>

            <div className="border-t border-border pt-4">
              <div className="mb-2 flex flex-wrap items-baseline justify-between gap-1">
                <p className="text-sm font-semibold text-foreground">Compared With Previous Snapshot</p>
                {comparison.data?.status === "AVAILABLE" && (
                  <p className="text-xs text-muted-foreground">
                    Compared with: <span className="font-medium text-foreground">{formatLongDate(comparison.data.previous_snapshot_date)}</span>
                  </p>
                )}
              </div>

              {comparison.isLoading && <CardSkeleton />}

              {comparison.data?.status === "DATA_NOT_AVAILABLE" && (
                <p className="text-sm italic text-muted-foreground">
                  {comparison.data.reason ?? "Historical comparison is not available yet."}
                </p>
              )}

              {comparison.data?.status === "AVAILABLE" && (
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <MetricComparisonTile
                    label="Outstanding Change"
                    comparison={comparison.data.comparisons.outstanding}
                    formatValue={(v) => formatCompactInr(v)}
                    higherIsBetter={false}
                  />
                  <MetricComparisonTile
                    label="Sales Change"
                    comparison={comparison.data.comparisons.sales}
                    formatValue={(v) => formatCompactInr(v)}
                    higherIsBetter
                  />
                  <MetricComparisonTile
                    label="Low Stock Change"
                    comparison={comparison.data.comparisons.low_stock}
                    formatValue={(v) => formatNumber(v)}
                    higherIsBetter={false}
                  />
                  <MetricComparisonTile
                    label="Out of Stock Change"
                    comparison={comparison.data.comparisons.out_of_stock}
                    formatValue={(v) => formatNumber(v)}
                    higherIsBetter={false}
                  />
                </div>
              )}
            </div>

            <p className="text-xs italic text-muted-foreground">
              {summary.data.briefing.generated_by} · {summary.data.data_authority_note}
            </p>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

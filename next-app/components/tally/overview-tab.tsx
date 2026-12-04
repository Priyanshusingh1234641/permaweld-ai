"use client";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { MetricCard } from "@/components/dashboard/metric-card";
import { useTallyOverview } from "@/hooks/use-tally";
import { formatCompactInr, formatLongDate } from "@/lib/utils/format";
import { usePeriodSelection } from "@/stores/period-store";

// Port of web/src/pages/Tally.tsx's OverviewTab. Batch 2 (2026-12-02) —
// every figure here now comes from the real, Tally-synced store (see
// types/tally.ts's own header comment); a `null` value renders as "Not
// available" via MetricCard, never a fabricated 0. Added 2026-12-04 —
// follows the shared global period selector for sales_summary only;
// health/working_capital/stock_summary/outstanding_summary are current-
// state snapshots unaffected by the selector (see fastapi_service/
// routers/tally.py's own /overview docstring).
export function TallyOverviewTab() {
  const period = usePeriodSelection();
  const { data, isLoading, isError, refetch } = useTallyOverview(period.range);

  if (isLoading) return <SectionSkeleton rows={4} />;
  if (isError || !data) return <ErrorState description="Could not load the Tally overview." onRetry={() => refetch()} />;

  const tone =
    data.health.status === "Healthy" ? "success" : data.health.status === "Watch" ? "neutral" : data.health.status === "Caution" ? "warning" : "danger";

  return (
    <div>
      <p className="mb-3 text-xs text-muted-foreground">
        Tally data as of {data.as_of ? formatLongDate(data.as_of) : "Not available"}
        {data.health.stale && " — stale, a sync is due"}
      </p>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Business Health" value={`${data.health.score}/100 — ${data.health.status}`} tone={tone} />
        <MetricCard
          label="Revenue"
          value={data.sales_summary ? formatCompactInr(data.sales_summary.total_revenue) : null}
          tone="success"
        />
        <MetricCard
          label="Outstanding"
          value={data.outstanding_summary?.total_outstanding != null ? formatCompactInr(data.outstanding_summary.total_outstanding) : null}
          tone="warning"
        />
        <MetricCard
          label="Out of Stock"
          value={data.stock_summary ? `${data.stock_summary.out_of_stock} products` : null}
          tone={data.stock_summary && data.stock_summary.out_of_stock > 0 ? "danger" : "success"}
        />
      </div>

      {data.health.alerts.length > 0 && (
        <div className="mt-4 space-y-2">
          {data.health.alerts.map((a, i) => (
            <div key={i} className="rounded-[var(--radius-control)] border border-danger/40 bg-danger-soft px-4 py-2 text-sm text-foreground">
              {a}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

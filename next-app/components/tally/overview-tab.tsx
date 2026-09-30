"use client";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { MetricCard } from "@/components/dashboard/metric-card";
import { useTallyOverview } from "@/hooks/use-tally";
import { formatCompactInr } from "@/lib/utils/format";

// Port of web/src/pages/Tally.tsx's OverviewTab.
export function TallyOverviewTab() {
  const { data, isLoading, isError, refetch } = useTallyOverview();

  if (isLoading) return <SectionSkeleton rows={4} />;
  if (isError || !data) return <ErrorState description="Could not load the Tally overview." onRetry={() => refetch()} />;

  const tone =
    data.health.status === "Healthy" ? "success" : data.health.status === "Watch" ? "neutral" : data.health.status === "Caution" ? "warning" : "danger";

  return (
    <div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Business Health" value={`${data.health.score}/100 — ${data.health.status}`} tone={tone} />
        <MetricCard label="Revenue" value={formatCompactInr(data.sales_summary.total_revenue)} tone="success" />
        <MetricCard label="Outstanding" value={formatCompactInr(data.outstanding_summary.total_outstanding)} tone="warning" />
        <MetricCard label="Out of Stock" value={`${data.stock_summary.oos_count} products`} tone={data.stock_summary.oos_count > 0 ? "danger" : "success"} />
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

      <div className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        {Object.entries(data.files).map(([name, ok]) => (
          <div key={name} className="rounded-[var(--radius-control)] border border-border p-3">
            {name}: <b className={ok ? "text-success" : "text-danger"}>{ok ? "Available" : "Missing"}</b>
          </div>
        ))}
      </div>
    </div>
  );
}

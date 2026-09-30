import type { StockHealthSummary } from "@/types/stock-intelligence";
import { DataQualityBadge } from "@/components/ui/badge";
import { MetricCard } from "@/components/dashboard/metric-card";
import { formatNumber } from "@/lib/utils/format";

// Smart Features Phase 4. `data_quality` reuses the existing
// agent_core.orchestration.insight_combiner.assess_data_quality() roll-up
// (the same HIGH/MEDIUM/LOW concept Approvals/Insights already use) — this
// component only renders it, via the existing DataQualityBadge.
export function StockHealthSummaryCard({ summary }: { summary: StockHealthSummary }) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <DataQualityBadge quality={summary.data_quality} />
        <span className="text-xs text-muted-foreground">{summary.data_quality_reason}</span>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <MetricCard label="Total Products" value={formatNumber(summary.total_products)} />
        <MetricCard label="Healthy" value={formatNumber(summary.healthy_products)} tone="success" />
        <MetricCard label="Low Stock" value={formatNumber(summary.low_stock_products)} tone={summary.low_stock_products > 0 ? "warning" : "success"} />
        <MetricCard label="Critical Stock" value={formatNumber(summary.critical_stock_products)} tone={summary.critical_stock_products > 0 ? "danger" : "success"} />
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <MetricCard label="Fast Moving" value={formatNumber(summary.fast_moving_products)} tone="success" />
        <MetricCard label="No Recent Movement" value={formatNumber(summary.no_recent_movement_products)} />
        {summary.data_unavailable_products > 0 && <MetricCard label="Data Unavailable" value={formatNumber(summary.data_unavailable_products)} />}
      </div>
    </div>
  );
}

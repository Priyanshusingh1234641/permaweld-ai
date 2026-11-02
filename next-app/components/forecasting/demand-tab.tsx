"use client";
import { DataTable } from "@/components/shared/data-table";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { SourceBadge } from "@/components/ui/badge";
import { useStockDemand } from "@/hooks/use-forecasting";

// Port of web/src/pages/Forecasting.tsx's DemandTab —
// GET /api/forecasting/demand. HEURISTIC + STALE: `days_remaining` and
// `restock_by` assume a flat 15% of stock value is consumed monthly
// (forecasting.py::predict_stock_demand()), not real sales velocity, and
// read from the same confirmed-stale SQLite `stock` snapshot Import
// Planning's Sales Velocity tab already flags (Batch 4).
export function DemandTab() {
  const { data, isLoading, isError, refetch } = useStockDemand();

  if (isLoading) return <SectionSkeleton rows={6} variant="shimmer" />;
  if (isError || !data) return <ErrorState description="Could not load stock demand data." onRetry={() => refetch()} />;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 rounded-[var(--radius-control)] border border-warning/40 bg-warning-soft p-3">
        <SourceBadge kind="HEURISTIC" />
        <SourceBadge kind="STALE" />
        <p className="text-xs text-foreground/80">
          &quot;Days Remaining&quot; assumes a flat 15% of stock value is consumed monthly — not derived from real
          sales history — and reads the same SQLite snapshot confirmed stale on the Import Planning page.
        </p>
      </div>
      <DataTable rows={data.rows} searchable emptyLabel="No demand data available." />
    </div>
  );
}

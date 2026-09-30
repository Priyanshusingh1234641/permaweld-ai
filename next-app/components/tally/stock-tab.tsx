"use client";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { MetricCard } from "@/components/dashboard/metric-card";
import { NoDataWarning } from "./no-data-warning";
import { useTallyStock } from "@/hooks/use-tally";
import { formatNumber } from "@/lib/utils/format";

// Port of web/src/pages/Tally.tsx's StockTab.
export function TallyStockTab() {
  const { data, isLoading, isError, refetch } = useTallyStock();

  if (isLoading) return <SectionSkeleton rows={3} />;
  if (isError || !data) return <ErrorState description="Could not load Tally stock data." onRetry={() => refetch()} />;
  if (data.total_products === 0) return <NoDataWarning hint="Export tally_stock.xlsx from Tally → Stock Summary." />;

  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
      <MetricCard label="Products" value={formatNumber(data.total_products)} tone="success" />
      <MetricCard label="Out of Stock" value={data.oos_count} tone="danger" />
      <MetricCard label="Low Stock" value={data.low_stock_count} tone="warning" />
    </div>
  );
}

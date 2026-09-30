"use client";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { MetricCard } from "@/components/dashboard/metric-card";
import { NoDataWarning } from "./no-data-warning";
import { useTallyPurchases } from "@/hooks/use-tally";
import { formatCompactInr } from "@/lib/utils/format";

// Port of web/src/pages/Tally.tsx's PurchasesTab.
export function TallyPurchasesTab() {
  const { data, isLoading, isError, refetch } = useTallyPurchases();

  if (isLoading) return <SectionSkeleton rows={3} />;
  if (isError || !data) return <ErrorState description="Could not load Tally purchases data." onRetry={() => refetch()} />;
  if (!data.total_bills) return <NoDataWarning hint="Export tally_purchases.xlsx from Tally → Purchase Register." />;

  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
      <MetricCard label="Total Purchases" value={formatCompactInr(data.total_purchases ?? 0)} />
      <MetricCard label="Vendors" value={data.unique_vendors ?? 0} tone="success" />
      <MetricCard label="Bills" value={data.total_bills ?? 0} tone="warning" />
    </div>
  );
}

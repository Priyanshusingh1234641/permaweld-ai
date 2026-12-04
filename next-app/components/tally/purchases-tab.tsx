"use client";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { MetricCard } from "@/components/dashboard/metric-card";
import { NoDataWarning } from "./no-data-warning";
import { useTallyPurchases } from "@/hooks/use-tally";
import { formatCompactInr } from "@/lib/utils/format";
import { usePeriodSelection } from "@/stores/period-store";

// Port of web/src/pages/Tally.tsx's PurchasesTab. Batch 2 (2026-12-02) —
// now the real, Tally-synced voucher-level purchase figure (matches
// Tally's own Purchase Register exactly), not the old tally_purchases.xlsx
// export. Added 2026-12-04 — follows the shared global period selector.
export function TallyPurchasesTab() {
  const period = usePeriodSelection();
  const { data, isLoading, isError, refetch } = useTallyPurchases(period.range);

  if (isLoading) return <SectionSkeleton rows={3} />;
  if (isError || !data) return <ErrorState description="Could not load Tally purchases data." onRetry={() => refetch()} />;
  if (!data.total_vendors) return <NoDataWarning hint="Waiting for the real Tally purchase sync to run." />;

  return (
    <div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <MetricCard label="Total Purchases" value={data.total_purchases != null ? formatCompactInr(data.total_purchases) : null} />
        <MetricCard label="Vendors" value={data.total_vendors} tone="success" />
      </div>
      {data.top_vendors.length > 0 && (
        <div className="mt-4 space-y-1">
          {data.top_vendors.map((v) => (
            <div key={v.vendor} className="flex items-center justify-between rounded-[var(--radius-control)] border border-border px-3 py-2 text-sm">
              <span className="text-foreground">{v.vendor}</span>
              <span className="font-medium text-muted-foreground">{formatCompactInr(v.amount)}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

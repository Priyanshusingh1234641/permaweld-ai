"use client";
import { DataTable } from "@/components/shared/data-table";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { MetricCard } from "@/components/dashboard/metric-card";
import { useEntries } from "@/hooks/use-data-entry";

// Port of web/src/pages/DataEntry.tsx's ViewEntriesTab/EntryTable — reuses
// the shared DataTable rather than a bespoke table per entry kind.
export function ViewEntriesTab({ show }: { show: ("sales" | "billing" | "tender" | "stock")[] }) {
  const { data, isLoading, isError, refetch } = useEntries(show);

  if (isLoading) return <SectionSkeleton rows={4} />;
  if (isError) return <ErrorState description="Could not load recent entries." onRetry={() => refetch()} />;
  if (!data) return null;

  return (
    <div className="space-y-6">
      {show.includes("sales") && (
        <div>
          <h4 className="mb-2 text-sm font-semibold text-foreground">
            📦 Sales Entries <span className="font-normal text-muted-foreground">({(data.sales ?? []).length})</span>
          </h4>
          <DataTable rows={data.sales ?? []} emptyLabel="No new entries yet" />
        </div>
      )}
      {show.includes("billing") && (
        <div>
          <h4 className="mb-2 text-sm font-semibold text-foreground">
            💳 Billing Entries <span className="font-normal text-muted-foreground">({(data.billing ?? []).length})</span>
          </h4>
          <DataTable rows={data.billing ?? []} emptyLabel="No new entries yet" />
        </div>
      )}
      {show.includes("tender") && (
        <div>
          <h4 className="mb-2 text-sm font-semibold text-foreground">
            📝 Tender Entries <span className="font-normal text-muted-foreground">({(data.tender ?? []).length})</span>
          </h4>
          <DataTable rows={data.tender ?? []} emptyLabel="No new entries yet" />
        </div>
      )}
      {show.includes("stock") && data.stock && (
        <div>
          <div className="mb-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <MetricCard label="Total In" value={`${data.stock.total_in} units`} />
            <MetricCard label="Total Out" value={`${data.stock.total_out} units`} />
          </div>
          <h4 className="mb-2 text-sm font-semibold text-foreground">
            📦 Stock Entries <span className="font-normal text-muted-foreground">({data.stock.rows.length})</span>
          </h4>
          <DataTable rows={data.stock.rows} emptyLabel="No new entries yet" />
        </div>
      )}
    </div>
  );
}

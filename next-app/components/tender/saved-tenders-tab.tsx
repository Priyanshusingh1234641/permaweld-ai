"use client";
import { DataTable } from "@/components/shared/data-table";
import { MetricCard } from "@/components/dashboard/metric-card";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { formatInr } from "@/lib/utils/format";
import { useSavedTenders } from "@/hooks/use-tender";

// Port of web/src/pages/Tender.tsx's SavedTendersTab — reuses DataTable
// for the search+table instead of the legacy page's own hand-rolled one.
export function SavedTendersTab() {
  const { data, isLoading, isError, refetch } = useSavedTenders();

  if (isLoading) return <SectionSkeleton rows={5} />;
  if (isError) return <ErrorState description="Could not load saved tenders." onRetry={() => refetch()} />;

  const rows = data?.rows ?? [];
  const totalValue = rows.reduce((s, r) => s + (Number(r.tender_value) || 0), 0);
  const won = rows.filter((r) => r.status === "Won").length;

  const displayRows = rows.map((r) => ({
    "Offer No": r.offer_no,
    Client: r.client_name,
    Category: r.category,
    Value: formatInr(Number(r.tender_value) || 0),
    Status: r.status,
    Date: r.date,
  }));

  return (
    <div>
      <div className="mb-4 grid grid-cols-3 gap-3">
        <MetricCard label="Total Tenders" value={rows.length} tone="success" />
        <MetricCard label="Total Value" value={formatInr(totalValue)} />
        <MetricCard label="Won" value={won} tone="warning" />
      </div>
      <DataTable rows={displayRows} searchable emptyLabel="No saved tenders yet." />
    </div>
  );
}

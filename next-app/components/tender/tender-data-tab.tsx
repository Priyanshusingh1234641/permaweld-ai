"use client";
import { DataTable } from "@/components/shared/data-table";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { useTenderData } from "@/hooks/use-tender";

// Port of web/src/pages/Tender.tsx's Data tab — the legacy page hand-rolled
// its own search+table here; reused as DataTable instead per the "do not
// duplicate DataTable" rule. columns is capped to the first 8 keys to match
// the legacy component's `.slice(0, 8)`.
export function TenderDataTab() {
  const { data, isLoading, isError, refetch } = useTenderData();

  if (isLoading) return <SectionSkeleton rows={6} />;
  if (isError) return <ErrorState description="Could not load tender data." onRetry={() => refetch()} />;

  const rows = data?.rows ?? [];
  const columns = rows.length > 0 ? Object.keys(rows[0]).slice(0, 8) : undefined;

  return <DataTable rows={rows} columns={columns} searchable emptyLabel="No tender data available." />;
}

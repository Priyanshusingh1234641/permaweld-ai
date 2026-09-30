"use client";
import { DataTable } from "@/components/shared/data-table";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { useVisits } from "@/hooks/use-visit-tracker";

// Port of web/src/pages/VisitTracker.tsx's AllVisitsTab — reuses the
// shared DataTable instead of the legacy page's own hand-rolled table,
// capped at the first 8 columns like the legacy `.slice(0, 8)`.
export function AllVisitsTab() {
  const { data, isLoading, isError, refetch } = useVisits();

  if (isLoading) return <SectionSkeleton rows={6} />;
  if (isError) return <ErrorState description="Could not load visits." onRetry={() => refetch()} />;

  const rows = data?.rows ?? [];
  const columns = rows.length > 0 ? Object.keys(rows[0]).slice(0, 8) : undefined;

  return <DataTable rows={rows} columns={columns} searchable emptyLabel="No visits logged yet." />;
}

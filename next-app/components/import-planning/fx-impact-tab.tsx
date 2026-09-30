"use client";
import { DataTable } from "@/components/shared/data-table";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { FreshnessNotice } from "./freshness-notice";
import { useFxImpact } from "@/hooks/use-import-planning";

// Port of web/src/pages/ImportPlanning.tsx's FX Impact tab —
// GET /api/import-planning/fx-impact. ESTIMATED: assumes a flat 30% of
// each product's value is USD-linked (import_planning.py::get_fx_impact_analysis()) —
// a simplifying assumption, not a per-product real import-cost
// breakdown.
export function FxImpactTab() {
  const { data, isLoading, isError, refetch } = useFxImpact();

  if (isLoading) return <SectionSkeleton rows={6} />;
  if (isError || !data) return <ErrorState description="Could not load FX impact data." onRetry={() => refetch()} />;

  return (
    <div className="space-y-3">
      <FreshnessNotice lastUpdated={data.source_last_updated} />
      <p className="text-xs text-muted-foreground">
        ESTIMATED — assumes a flat 30% of each product&apos;s value is USD-linked; not a per-product real import-cost
        breakdown.
      </p>
      <DataTable rows={data.rows} emptyLabel="No FX impact data available." />
    </div>
  );
}

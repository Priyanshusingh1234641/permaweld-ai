"use client";
import { DataTable } from "@/components/shared/data-table";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { FreshnessNotice } from "./freshness-notice";
import { useStockAging } from "@/hooks/use-import-planning";
import { formatInr } from "@/lib/utils/format";

// Port of web/src/pages/ImportPlanning.tsx's aging tab —
// GET /api/import-planning/stock-aging. `status`/`priority` are
// ESTIMATED classifications (fixed value/balance thresholds in
// import_planning.py::get_stock_aging_analysis()) applied to real
// closing-balance figures from the (stale — see the freshness notice)
// SQLite snapshot — not a true days-in-stock aging calculation.
export function StockAgingTab() {
  const { data, isLoading, isError, refetch } = useStockAging();

  if (isLoading) return <SectionSkeleton rows={6} />;
  if (isError || !data) return <ErrorState description="Could not load stock aging data." onRetry={() => refetch()} />;

  const displayRows = data.rows.map((r) => ({
    Product: r.product_name,
    Category: r.category,
    "Closing Balance": r.closing_bal,
    Value: formatInr(r.value),
    "Status (est.)": r.status,
    "Priority (est.)": r.priority,
    Reorder: r.reorder ? "Yes" : "No",
  }));

  return (
    <div className="space-y-3">
      <FreshnessNotice lastUpdated={data.source_last_updated} />
      <DataTable rows={displayRows} searchable emptyLabel="No stock aging data available." />
    </div>
  );
}

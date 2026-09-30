"use client";
import { DataTable } from "@/components/shared/data-table";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { FreshnessNotice } from "./freshness-notice";
import { useVelocity } from "@/hooks/use-import-planning";
import { SourceBadge } from "@/components/ui/badge";
import { formatInr } from "@/lib/utils/format";

// Port of web/src/pages/ImportPlanning.tsx's velocity tab —
// GET /api/import-planning/velocity. The column literally named
// "velocity_score" is preserved verbatim (never silently renamed to
// sound more legitimate), but is explicitly labeled HEURISTIC here: it is
// a stock-VALUE quartile (import_planning.py::get_sales_velocity()`'s
// `pd.qcut(stock["value"], q=4, ...)`), not a measurement of how fast a
// product actually sells. A cheap, slow-moving product and an expensive,
// genuinely fast-moving one can each land in either bucket purely based
// on price. For real, per-event movement data, see the Stock Movement
// page (/stock-movement) — built from actual dispatch records, which is
// what this field's name might otherwise be mistaken for.
export function VelocityTab() {
  const { data, isLoading, isError, refetch } = useVelocity();

  if (isLoading) return <SectionSkeleton rows={6} />;
  if (isError || !data) return <ErrorState description="Could not load sales velocity data." onRetry={() => refetch()} />;

  const displayRows = data.rows.map((r) => ({
    Product: r.product_name,
    Category: r.category,
    "Closing Balance": r.closing_bal,
    "Stock Value": formatInr(r.value),
    "Value Share %": r.value_share,
    "\"Velocity Score\" (stock-value tier)": r.velocity_score,
    "Days Remaining (est.)": r.days_remaining,
  }));

  return (
    <div className="space-y-3">
      <FreshnessNotice lastUpdated={data.source_last_updated} />
      <div className="flex items-start gap-2 rounded-[var(--radius-control)] border border-warning/40 bg-warning-soft p-3">
        <SourceBadge kind="HEURISTIC" />
        <p className="text-xs text-foreground/80">
          &quot;Velocity Score&quot; here is a <b>stock-value quartile</b>, not real sales velocity — a product is
          labeled &quot;Very Fast&quot; because it is expensive, not because it moves quickly. &quot;Days
          Remaining&quot; is an ESTIMATE assuming a flat 10% of stock value is consumed monthly, not derived from
          actual sales history. For genuine per-event movement data, see the Stock Movement page.
        </p>
      </div>
      <DataTable rows={displayRows} searchable emptyLabel="No velocity data available." />
    </div>
  );
}

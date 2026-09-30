import { ArrowDown, ArrowUp, Minus } from "lucide-react";
import type { MetricComparison } from "@/types/daily-snapshot";
import { cn } from "@/lib/utils/cn";

// Smart Features Phase 2 — renders one AVAILABLE / DATA_NOT_AVAILABLE
// historical comparison. Shared between the dashboard's Daily Business
// Intelligence card and the Historical Intelligence page so both render
// this identically.
export function MetricComparisonTile({
  label,
  comparison,
  formatValue,
  higherIsBetter = true,
}: {
  label: string;
  comparison: MetricComparison;
  formatValue: (value: number) => string;
  /** Whether an increase is a good outcome (sales) or a bad one (outstanding, low/out-of-stock counts). */
  higherIsBetter?: boolean;
}) {
  if (comparison.status !== "AVAILABLE" || comparison.absolute_change === undefined) {
    return (
      <div className="rounded-[var(--radius-control)] border border-border bg-surface-muted/40 p-3">
        <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{label}</p>
        <p className="mt-1 text-sm italic text-muted-foreground">Data Not Available</p>
        {comparison.reason && <p className="mt-0.5 text-xs text-muted-foreground">{comparison.reason}</p>}
      </div>
    );
  }

  const change = comparison.absolute_change;
  const isFlat = change === 0;
  const isUp = change > 0;
  const good = isFlat ? null : isUp === higherIsBetter;
  const Icon = isFlat ? Minus : isUp ? ArrowUp : ArrowDown;
  const colorClass = isFlat ? "text-muted-foreground" : good ? "text-success" : "text-danger";

  return (
    <div className="rounded-[var(--radius-control)] border border-border bg-surface-muted/40 p-3">
      <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{label}</p>
      <p className={cn("mt-1 flex items-center gap-1 text-sm font-semibold", colorClass)}>
        <Icon className="size-3.5" />
        {formatValue(Math.abs(change))}
        {comparison.percentage_change !== null && comparison.percentage_change !== undefined && (
          <span className="font-normal">({comparison.percentage_change > 0 ? "+" : ""}{comparison.percentage_change}%)</span>
        )}
      </p>
      <p className="mt-0.5 text-xs text-muted-foreground">
        {formatValue(comparison.previous_value ?? 0)} → {formatValue(comparison.current_value ?? 0)}
      </p>
    </div>
  );
}

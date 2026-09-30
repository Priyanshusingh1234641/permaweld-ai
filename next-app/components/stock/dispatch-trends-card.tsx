import { TrendingUp, TrendingDown, Minus } from "lucide-react";
import type { DispatchConsumptionTrends } from "@/types/stock-intelligence";
import { SourceBadge } from "@/components/ui/badge";
import { EmptyState } from "@/components/shared/state-views";
import { formatNumber } from "@/lib/utils/format";

// Phase 12, Part 4 — Dispatch Consumption Trends. Renders exactly what
// agent_core/stock_intelligence/dispatch_trends.py already computed from
// the real Dispatch Log — a fixed historical window, never a live/current
// trend. Every product without enough recorded dispatch dates shows DATA
// NOT AVAILABLE rather than a guessed direction.
const TREND_ICON = { INCREASING: TrendingUp, DECREASING: TrendingDown, STEADY: Minus } as const;
const TREND_COLOR = { INCREASING: "text-success", DECREASING: "text-danger", STEADY: "text-muted-foreground" } as const;

export function DispatchTrendsCard({ data }: { data: DispatchConsumptionTrends }) {
  if (data.status === "DATA_NOT_AVAILABLE" || !data.products) {
    return (
      <EmptyState
        icon={Minus}
        title="Dispatch consumption trends unavailable"
        description={`DATA NOT AVAILABLE — ${data.reason ?? "no dispatch log data found."}`}
      />
    );
  }

  const classified = data.products.filter((p) => p.trend);
  const unavailable = data.products.filter((p) => p.status === "DATA_NOT_AVAILABLE");

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <SourceBadge kind="REAL" />
        <p className="text-xs text-muted-foreground">{data.coverage_note}</p>
      </div>
      {data.trend_classification_rule && <p className="text-xs italic text-muted-foreground">{data.trend_classification_rule}</p>}

      {data.weekly_totals && data.weekly_totals.length > 0 && (
        <div>
          <p className="mb-2 text-sm font-semibold text-foreground">Weekly dispatched quantity (all products)</p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted-foreground">
                  <th className="py-2 pr-3">Week starting</th>
                  <th className="py-2 pr-3">Total dispatched qty</th>
                </tr>
              </thead>
              <tbody>
                {data.weekly_totals.map((w) => (
                  <tr key={w.week_starting} className="border-b border-border/60 last:border-0">
                    <td className="py-2 pr-3 text-foreground">{w.week_starting}</td>
                    <td className="py-2 pr-3 tabular-nums text-foreground">{formatNumber(w.total_qty)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div>
        <p className="mb-2 text-sm font-semibold text-foreground">
          Per-product trend <span className="font-normal text-muted-foreground">({classified.length} classified, {unavailable.length} insufficient data)</span>
        </p>
        {classified.length === 0 ? (
          <p className="text-sm italic text-muted-foreground">No product currently has enough recorded dispatch dates to classify a trend.</p>
        ) : (
          <ul className="space-y-1.5">
            {classified.map((p) => {
              const Icon = TREND_ICON[p.trend!];
              return (
                <li key={p.product} className="flex items-center justify-between gap-2 rounded-[var(--radius-control)] border border-border px-3 py-2 text-sm">
                  <span className="text-foreground">{p.product}</span>
                  <span className={`flex items-center gap-1.5 font-medium ${TREND_COLOR[p.trend!]}`}>
                    <Icon className="h-4 w-4" />
                    {p.trend}
                    <span className="font-normal text-muted-foreground">
                      ({formatNumber(p.earlier_half_qty ?? 0)} → {formatNumber(p.recent_half_qty ?? 0)})
                    </span>
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}

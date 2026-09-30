import { TrendingUp, TrendingDown, Minus } from "lucide-react";
import type { ProductTrendsResult } from "@/types/sales-intelligence";
import { SourceBadge } from "@/components/ui/badge";
import { EmptyState } from "@/components/shared/state-views";
import { formatInr } from "@/lib/utils/format";

// Phase 12, Part 5 — Product Sales Trends. Renders exactly what
// agent_core/agents/sales_intelligence_agent.py::_product_trends() already
// computed — a still-accumulating fiscal year is excluded from the
// comparison rather than silently distorting every product's trend (see
// PRODUCT_TREND_MIN_YEAR_COMPLETENESS_RATIO). No sales target is claimed or
// implied anywhere here.
const TREND_ICON = { INCREASING: TrendingUp, DECREASING: TrendingDown, STEADY: Minus } as const;
const TREND_COLOR = { INCREASING: "text-success", DECREASING: "text-danger", STEADY: "text-muted-foreground" } as const;

export function ProductTrendsCard({ data }: { data: ProductTrendsResult }) {
  if (data.status === "DATA_NOT_AVAILABLE" || !data.products || !data.compared_years) {
    return (
      <EmptyState
        icon={Minus}
        title="Product sales trends unavailable"
        description={`DATA NOT AVAILABLE — ${data.reason ?? "not enough complete fiscal years to compare."}`}
      />
    );
  }

  const { from, to } = data.compared_years;
  const fromKey = `revenue_${from}`;
  const toKey = `revenue_${to}`;

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <SourceBadge kind="REAL" />
        <p className="text-xs text-muted-foreground">{data.coverage_note}</p>
      </div>
      {data.trend_classification_rule && <p className="text-xs italic text-muted-foreground">{data.trend_classification_rule}</p>}

      <ul className="space-y-1.5">
        {data.products.map((p) => {
          const Icon = TREND_ICON[p.trend];
          const fromVal = Number(p[fromKey] ?? 0);
          const toVal = Number(p[toKey] ?? 0);
          return (
            <li key={p.product} className="flex items-center justify-between gap-2 rounded-[var(--radius-control)] border border-border px-3 py-2 text-sm">
              <span className="text-foreground">{p.product}</span>
              <span className={`flex items-center gap-1.5 font-medium ${TREND_COLOR[p.trend]}`}>
                <Icon className="h-4 w-4" />
                {p.trend}
                <span className="font-normal text-muted-foreground">
                  ({formatInr(fromVal)} → {formatInr(toVal)})
                </span>
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

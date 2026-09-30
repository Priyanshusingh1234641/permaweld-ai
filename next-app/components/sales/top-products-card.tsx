import type { TopProductsResult } from "@/types/sales-intelligence";
import { SourceBadge } from "@/components/ui/badge";
import { EmptyState } from "@/components/shared/state-views";
import { formatInr } from "@/lib/utils/format";
import { Package } from "lucide-react";

// Smart Features Phase 4 (already computed by SalesIntelligenceAgent's
// existing TOP_PRODUCTS capability) — this component only surfaces it;
// no new calculation.
export function TopProductsCard({ data }: { data: TopProductsResult }) {
  if (data.status === "DATA_NOT_AVAILABLE" || !data.top_products || data.top_products.length === 0) {
    return <EmptyState icon={Package} title="No product revenue data" description="DATA NOT AVAILABLE." />;
  }

  return (
    <div className="space-y-3">
      <SourceBadge kind="REAL" />
      <ol className="space-y-1.5">
        {data.top_products.map((p, i) => (
          <li key={p.product} className="flex items-center justify-between gap-2 rounded-[var(--radius-control)] border border-border px-3 py-2 text-sm">
            <span className="text-foreground">
              <span className="mr-2 text-xs text-muted-foreground">#{i + 1}</span>
              {p.product}
            </span>
            <span className="font-medium tabular-nums text-foreground">{formatInr(p.revenue)}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

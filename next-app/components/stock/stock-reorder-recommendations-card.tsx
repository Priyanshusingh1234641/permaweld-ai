import { PackageSearch } from "lucide-react";
import type { StockReorderRecommendations } from "@/types/stock-intelligence";
import { SourceBadge } from "@/components/ui/badge";
import { EmptyState } from "@/components/shared/state-views";

// Phase 12 — Part 2. Surfaces InventoryAgent's existing, already-tested
// STRONG/WEAK reorder-candidate classification (Phase 3), which was already
// computed on every dispatch of inventory_agent but never reached this page
// before this phase. No new calculation here — this component only renders
// what agent_core/agents/inventory_agent.py::_reorder_recommendations()
// already returns.
//
// READ-ONLY by construction: this is a candidate list only. Nothing here
// creates a purchase order, a Tally entry, a stock adjustment, or a
// supplier order — there is no action button, only text.
export function StockReorderRecommendationsCard({ data }: { data: StockReorderRecommendations }) {
  if (data.status === "DATA_NOT_AVAILABLE" || !data.strong_candidates) {
    return (
      <EmptyState
        icon={PackageSearch}
        title="No reorder candidates available"
        description="DATA NOT AVAILABLE — no out-of-stock products found, or stock data could not be loaded."
      />
    );
  }

  const { strong_candidates: strong, weak_candidates: weak = [] } = data;

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <SourceBadge kind="REAL" />
        <p className="text-xs text-muted-foreground">
          A deterministic candidate list built from real current-stock and real dispatch-log data — not a
          purchase order, and not a suggested quantity. {data.definition}
        </p>
      </div>

      <div>
        <p className="mb-2 text-sm font-semibold text-foreground">
          Strong candidates <span className="font-normal text-muted-foreground">— out of stock with recent real dispatch activity</span>
        </p>
        {strong.length === 0 ? (
          <p className="text-sm italic text-muted-foreground">None right now.</p>
        ) : (
          <ul className="flex flex-wrap gap-2">
            {/* Live-review fix — these are plain product-name strings, and
                the same name can legitimately repeat (distinct pack-size
                SKUs both out of stock — see product-stock-table.tsx's own
                comment for the confirmed real root cause); keying by the
                string alone collided and triggered React's duplicate-key
                warning. No pack/category info exists on this plain
                string[] to disambiguate visually, so the index is the
                only available tiebreaker here. */}
            {strong.map((p, i) => (
              <li key={`${p}-${i}`} className="rounded-[var(--radius-control)] border border-danger/40 bg-danger-soft px-2.5 py-1 text-sm text-foreground">
                {p}
              </li>
            ))}
          </ul>
        )}
      </div>

      <div>
        <p className="mb-2 text-sm font-semibold text-foreground">
          Weak candidates <span className="font-normal text-muted-foreground">— out of stock, no recorded recent activity</span>
        </p>
        {weak.length === 0 ? (
          <p className="text-sm italic text-muted-foreground">None right now.</p>
        ) : (
          <ul className="flex flex-wrap gap-2">
            {/* Live-review fix — same reasoning as the strong-candidates
                list above. */}
            {weak.map((p, i) => (
              <li key={`${p}-${i}`} className="rounded-[var(--radius-control)] border border-border bg-surface-muted px-2.5 py-1 text-sm text-muted-foreground">
                {p}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

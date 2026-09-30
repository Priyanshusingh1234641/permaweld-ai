import type { StockReconciliation } from "@/types/stock-intelligence";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/shared/state-views";
import { MetricCard } from "@/components/dashboard/metric-card";
import { formatNumber } from "@/lib/utils/format";
import { ClipboardCheck } from "lucide-react";

// Smart Features Phase 4. Reconciliation compares Expected Stock (Opening
// - Verified Dispatched) against Actual Current Stock PURELY AS A CHECK —
// never used to derive or override the authoritative current_stock value.
// A discrepancy is shown, never silently corrected.
export function StockReconciliationTable({ reconciliation }: { reconciliation: StockReconciliation }) {
  return (
    <div className="space-y-4">
      <p className="text-xs text-muted-foreground">{reconciliation.note}</p>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <MetricCard label="Products Checked" value={formatNumber(reconciliation.products_checked)} />
        <MetricCard label="Matched" value={formatNumber(reconciliation.matched_count)} tone="success" />
        <MetricCard label="Discrepancies" value={formatNumber(reconciliation.discrepancy_count)} tone={reconciliation.discrepancy_count > 0 ? "warning" : "success"} />
        <MetricCard label="Not Checkable" value={formatNumber(reconciliation.unavailable_for_check_count)} />
      </div>

      {reconciliation.discrepancies.length === 0 ? (
        <EmptyState icon={ClipboardCheck} title="No discrepancies" description="Every checkable product's entered Balance matches Opening minus Verified Dispatched." />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted-foreground">
                <th className="py-2 pr-3">Product</th>
                <th className="py-2 pr-3">Expected Stock</th>
                <th className="py-2 pr-3">Actual Current Stock</th>
                <th className="py-2 pr-3">Difference</th>
                <th className="py-2 pr-3">Status</th>
              </tr>
            </thead>
            <tbody>
              {reconciliation.discrepancies.map((row) => (
                <tr key={row.product} className="border-b border-border/60 last:border-0">
                  <td className="py-2 pr-3 font-medium text-foreground">{row.product}</td>
                  <td className="py-2 pr-3 tabular-nums text-muted-foreground">{formatNumber(row.expected_stock)}</td>
                  <td className="py-2 pr-3 tabular-nums text-foreground">{formatNumber(row.actual_current_stock)}</td>
                  <td className="py-2 pr-3 tabular-nums text-muted-foreground">{row.difference > 0 ? "+" : ""}{formatNumber(row.difference)}</td>
                  <td className="py-2 pr-3">
                    <Badge variant="warning">{row.status}</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

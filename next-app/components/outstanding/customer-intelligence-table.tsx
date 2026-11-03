"use client";
import * as React from "react";
import type { OutstandingCustomerRow } from "@/types/outstanding-intelligence";
import { RiskBadge } from "@/components/ui/badge";
import { EmptyState } from "@/components/shared/state-views";
import { nativeSelectClass } from "@/components/shared/form-field";
import { formatInr, formatNumber } from "@/lib/utils/format";
import { fullNameTitleCase } from "@/components/dashboard/desk-page-header";
import { Users } from "lucide-react";

type SortKey = "priority" | "outstanding" | "risk" | "overdue";

const RISK_ORDER: Record<string, number> = { LOW: 0, MEDIUM: 1, HIGH: 2, CRITICAL: 3 };

// Smart Features Phase 3. Every row here is an OutstandingCustomerRow the
// backend already computed (agent_core/outstanding_intelligence/
// customer_intelligence.py) — this component only re-sorts the same array
// client-side; it never recalculates outstanding, risk, or aging.
export function CustomerIntelligenceTable({
  customers, onSelectCustomer,
}: {
  customers: OutstandingCustomerRow[];
  onSelectCustomer?: (client: string, totalOutstanding: number) => void;
}) {
  const [sortKey, setSortKey] = React.useState<SortKey>("priority");

  if (customers.length === 0) {
    return <EmptyState icon={Users} title="No customers with outstanding balances" />;
  }

  const sorted = [...customers].sort((a, b) => {
    switch (sortKey) {
      case "outstanding":
        return b.total_outstanding - a.total_outstanding;
      case "risk":
        return RISK_ORDER[b.risk] - RISK_ORDER[a.risk] || b.total_outstanding - a.total_outstanding;
      case "overdue":
        return (b.overdue_days ?? -1) - (a.overdue_days ?? -1);
      case "priority":
      default:
        return a.collection_priority_rank - b.collection_priority_rank;
    }
  });

  return (
    <div>
      <div className="mb-3 flex items-center justify-between gap-2">
        <p className="text-xs text-muted-foreground">{customers.length} customer(s) with an outstanding balance.</p>
        <label className="flex items-center gap-2 text-xs text-muted-foreground">
          Sort by
          <select className={nativeSelectClass} value={sortKey} onChange={(e) => setSortKey(e.target.value as SortKey)}>
            <option value="priority">Collection Priority</option>
            <option value="outstanding">Highest Outstanding</option>
            <option value="risk">Highest Risk</option>
            <option value="overdue">Most Overdue</option>
          </select>
        </label>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border text-left text-xs uppercase tracking-wide text-muted-foreground">
              <th className="py-2 pr-3">Rank</th>
              <th className="py-2 pr-3">Customer</th>
              <th className="py-2 pr-3">Outstanding</th>
              <th className="py-2 pr-3">Risk</th>
              <th className="py-2 pr-3">Overdue</th>
              {onSelectCustomer && <th className="py-2 pr-3">Collections</th>}
            </tr>
          </thead>
          <tbody>
            {sorted.map((c) => (
              <tr key={c.client} className="border-b border-border/60 last:border-0">
                <td className="py-2 pr-3 tabular-nums text-muted-foreground">#{c.collection_priority_rank}</td>
                {/* Live-review fix — display only; onSelectCustomer below
                    still gets c.client's real, untouched value (used as a
                    lookup key), never this display-only title-cased
                    copy. */}
                <td className="py-2 pr-3 font-medium text-foreground">{fullNameTitleCase(c.client)}</td>
                <td className="py-2 pr-3 tabular-nums text-foreground">{formatInr(c.total_outstanding)}</td>
                <td className="py-2 pr-3">
                  <RiskBadge level={c.risk.toLowerCase() as "low" | "medium" | "high" | "critical"} />
                </td>
                <td className="py-2 pr-3 text-muted-foreground">
                  {c.overdue_days === null ? (
                    <span className="italic">Data Not Available</span>
                  ) : c.is_overdue ? (
                    `${formatNumber(c.overdue_days)} day(s)`
                  ) : (
                    "Not overdue"
                  )}
                </td>
                {onSelectCustomer && (
                  <td className="py-2 pr-3">
                    <button
                      type="button"
                      className="text-xs font-medium text-primary underline-offset-2 hover:underline"
                      onClick={() => onSelectCustomer(c.client, c.total_outstanding)}
                    >
                      Receipts &amp; Follow-up
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

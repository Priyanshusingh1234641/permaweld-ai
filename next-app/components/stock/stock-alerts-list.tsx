import { AlertTriangle } from "lucide-react";
import type { StockAlert } from "@/types/stock-intelligence";
import { RiskBadge } from "@/components/ui/badge";
import { EmptyState } from "@/components/shared/state-views";
import { formatRelativeTime } from "@/lib/utils/format";

// Smart Features Phase 4. Same shape/behavior as
// components/outstanding/outstanding-alerts-list.tsx (Phase 3) — kept as a
// separate, small component rather than a shared abstraction so neither
// domain's tests need to change; every alert rendered here is already a
// plain, real object from the backend (agent_core/stock_intelligence/
// stock_alerts.py — reused InventoryAgent findings, an existing threshold,
// or this package's own reconciliation check). Invents nothing.
export function StockAlertsList({ alerts }: { alerts: StockAlert[] }) {
  if (alerts.length === 0) {
    return <EmptyState icon={AlertTriangle} title="No alerts" description="No exceptional stock risk detected right now." />;
  }

  return (
    <ul className="space-y-2">
      {alerts.map((alert, i) => (
        <li key={i} className="rounded-[var(--radius-control)] border border-border p-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <RiskBadge level={alert.severity.toLowerCase() as "low" | "medium" | "high" | "critical"} />
              <span className="text-sm font-medium text-foreground">{alert.type.replace(/_/g, " ")}</span>
            </div>
            <span className="whitespace-nowrap text-xs text-muted-foreground">{formatRelativeTime(alert.timestamp)}</span>
          </div>
          <p className="mt-1.5 text-sm text-muted-foreground">{alert.explanation}</p>
          <p className="mt-1 text-xs italic text-muted-foreground">Source: {alert.source}</p>
        </li>
      ))}
    </ul>
  );
}

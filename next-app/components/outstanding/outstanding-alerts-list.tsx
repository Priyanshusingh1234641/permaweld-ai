import { AlertTriangle } from "lucide-react";
import type { OutstandingAlert } from "@/types/outstanding-intelligence";
import { RiskBadge } from "@/components/ui/badge";
import { EmptyState } from "@/components/shared/state-views";
import { formatRelativeTime } from "@/lib/utils/format";

// Smart Features Phase 3. Every alert rendered here is already a plain,
// real object from the backend (agent_core/outstanding_intelligence/
// outstanding_alerts.py — reused OutstandingAgent findings, an existing
// threshold, or the existing aging-reconciliation check). This component
// invents nothing; it only renders what it is given.
export function OutstandingAlertsList({ alerts }: { alerts: OutstandingAlert[] }) {
  if (alerts.length === 0) {
    return <EmptyState icon={AlertTriangle} title="No alerts" description="No exceptional outstanding risk detected right now." />;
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

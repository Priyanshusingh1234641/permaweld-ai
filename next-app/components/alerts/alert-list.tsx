import Link from "next/link";
import { CheckCircle2 } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { RiskBadge, Badge, AlertStatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/shared/state-views";
import { groupAlertsBySeverity } from "@/lib/domain/alert-center";
import { formatRelativeTime } from "@/lib/utils/format";
import type { UnifiedAlert } from "@/types/alerts";

const CATEGORY_LABEL: Record<UnifiedAlert["category"], string> = {
  outstanding: "Outstanding",
  stock: "Stock",
  smart_stock: "Smart Stock",
  quotation: "Quotation",
  automation: "Automation",
  data_quality: "Data Quality",
  sales: "Sales",
  data_accuracy: "Data Accuracy",
};

export interface AlertListActions {
  /** Whether the CURRENT user's role is authorized to acknowledge this
   * specific alert's category — reuses the same per-category role gate
   * already used to decide whether to fetch that category at all. Never a
   * new permission. */
  canAcknowledge: (alert: UnifiedAlert) => boolean;
  onAcknowledge: (alert: UnifiedAlert) => void;
  isAcknowledging?: (alert: UnifiedAlert) => boolean;
}

// Smart Features Phase 7/8 — shared alert card renderer used by both the
// Alert Center page and the Command Center's Management Attention Panel,
// so the two never render the same underlying alert differently.
// Acknowledgement (Phase 8 Part 3) is entirely optional — omitting
// `actions` renders a plain read-only card, exactly as Phase 7 did.
export function AlertCard({ alert, actions }: { alert: UnifiedAlert; actions?: AlertListActions }) {
  const showAcknowledgeButton = actions && alert.status === "ACTIVE" && actions.canAcknowledge(alert);
  return (
    // Visual acceptance audit — hover:shadow-popover was a pre-existing,
    // silent no-op: .shadow-popover is a plain, UNLAYERED CSS class
    // (not a Tailwind utility), and unlayered CSS always beats
    // Tailwind's @layer utilities regardless of specificity (confirmed
    // live via computed style — see metric-card.tsx's full diagnosis).
    // Fixed with the arbitrary-value form plus Tailwind's trailing
    // `!important` modifier.
    <Card className="h-full transition-shadow hover:shadow-[var(--shadow-popover)]!">
      <CardContent className="flex h-full flex-col gap-2 p-5">
        <div className="flex flex-wrap items-center gap-1.5">
          <RiskBadge level={alert.severity.toLowerCase() as "low" | "medium" | "high" | "critical"} />
          <Badge variant="neutral">{CATEGORY_LABEL[alert.category]}</Badge>
          <AlertStatusBadge status={alert.status} />
        </div>
        <Link href={alert.href} className="text-sm font-medium text-foreground hover:underline">
          {alert.source}
        </Link>
        <p className="line-clamp-3 flex-1 text-xs text-muted-foreground">{alert.explanation}</p>
        <p className="text-xs font-medium text-foreground">{alert.recommendedAction}</p>
        <p className="text-xs text-muted-foreground">
          {formatRelativeTime(alert.timestamp) || alert.timestamp} · {alert.dataFreshness === "real" ? "Live data" : "Freshness unconfirmed"}
        </p>
        {showAcknowledgeButton && (
          <Button
            size="sm"
            variant="outline"
            className="mt-1 self-start"
            disabled={actions?.isAcknowledging?.(alert)}
            onClick={() => actions?.onAcknowledge(alert)}
          >
            {actions?.isAcknowledging?.(alert) ? "Marking as reviewed…" : "Mark as reviewed"}
          </Button>
        )}
      </CardContent>
    </Card>
  );
}

export function AlertList({ alerts, actions }: { alerts: UnifiedAlert[]; actions?: AlertListActions }) {
  if (alerts.length === 0) {
    return (
      <EmptyState
        icon={CheckCircle2}
        title="No alerts right now"
        description="Every source this center reads from is currently reporting no active alert."
      />
    );
  }

  const grouped = groupAlertsBySeverity(alerts);

  return (
    <div className="space-y-8">
      {grouped.map(({ severity, items }) => (
        <section key={severity} className="space-y-3">
          <div className="flex items-center gap-2">
            <RiskBadge level={severity.toLowerCase() as "low" | "medium" | "high" | "critical"} />
            <h2 className="font-display text-sm font-semibold text-foreground">{items.length} alert(s)</h2>
          </div>
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            {items.map((a) => (
              <AlertCard key={a.id} alert={a} actions={actions} />
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}

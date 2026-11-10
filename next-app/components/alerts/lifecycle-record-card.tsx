import Link from "next/link";
import { Card, CardContent } from "@/components/ui/card";
import { RiskBadge, Badge, AlertStatusBadge, SourceBadge } from "@/components/ui/badge";
import { formatDateTime, formatRelativeTime } from "@/lib/utils/format";
import { countReactivations, wasRecentlyReactivated } from "@/lib/domain/alert-lifecycle";
import type { AlertLifecycleRecord } from "@/types/alert-lifecycle";

const CATEGORY_LABEL: Record<AlertLifecycleRecord["category"], string> = {
  outstanding: "Outstanding",
  stock: "Stock",
  smart_stock: "Smart Stock",
  quotation: "Quotation",
  sales: "Sales",
  automation: "Automation",
  data_accuracy: "Data Accuracy",
};

const CATEGORY_HREF: Record<AlertLifecycleRecord["category"], string> = {
  outstanding: "/outstanding",
  stock: "/stock-intelligence",
  smart_stock: "/stock-intelligence",
  quotation: "/quotations",
  sales: "/command-center",
  automation: "/automation",
  data_accuracy: "/data-accuracy",
};

function humanizeType(type: string): string {
  return type.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

// Smart Features Phase 9 — one lifecycle record, shown identically on
// /alert-history and the Command Center's historical sections. Every
// field shown is read directly from the persisted lifecycle record —
// nothing here is computed beyond the plain, disclosed helpers in
// lib/domain/alert-lifecycle.ts (reactivation count, "recently
// reactivated" derivation).
export function LifecycleRecordCard({ record }: { record: AlertLifecycleRecord }) {
  const reactivations = countReactivations(record);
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
          <RiskBadge level={record.severity.toLowerCase() as "low" | "medium" | "high" | "critical"} />
          <Badge variant="neutral">{CATEGORY_LABEL[record.category]}</Badge>
          <Badge variant={record.status === "ACTIVE" ? "warning" : "success"}>{record.status}</Badge>
          <AlertStatusBadge status={record.acknowledgement_status} />
          {wasRecentlyReactivated(record) && <Badge variant="danger">REACTIVATED</Badge>}
          <SourceBadge kind="REAL" />
        </div>
        <Link href={CATEGORY_HREF[record.category]} className="text-sm font-medium text-foreground hover:underline">
          {humanizeType(record.type)}
        </Link>
        <p className="line-clamp-3 flex-1 text-xs text-muted-foreground">{record.explanation}</p>
        <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs text-muted-foreground">
          <span>First seen: {formatDateTime(record.first_seen_at)}</span>
          <span>Last seen: {formatRelativeTime(record.last_seen_at) || formatDateTime(record.last_seen_at)}</span>
          <span>Source: {record.source}</span>
          {reactivations > 0 && <span>Reappeared {reactivations} time{reactivations === 1 ? "" : "s"}</span>}
        </div>
        {record.acknowledgement && (
          <p className="text-xs text-muted-foreground">
            Acknowledged by {record.acknowledgement.acknowledged_by} ({record.acknowledgement.role}) ·{" "}
            {formatDateTime(record.acknowledgement.acknowledged_at)}
          </p>
        )}
      </CardContent>
    </Card>
  );
}

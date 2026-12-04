"use client";
import { Badge } from "@/components/ui/badge";
import { useTallyFreshness } from "@/hooks/use-freshness";
import type { TallyFreshness } from "@/types/freshness";

// Added 2026-12-04 (global period selector) — the shared "Tally data as
// of <date/time>" badge every Tally-data page shows, now with real
// amber/red staleness thresholds (fastapi_service/routers/tally.py's
// /freshness: amber beyond 24h, red beyond 4 days) and the company name,
// sourced from agent_core.tally_history.sync_cursor.get_overall_sync_
// freshness() — a sync-PROCESS health signal ("did the daily sync job
// actually run"), distinct from the older, simpler TallyDataAsOfBadge
// (components/shared/tally-data-as-of-badge.tsx, kept unchanged and
// still used by its existing 3 callers), which only ever shows the
// latest real voucher DATE with no color-coding.
const STATUS_TONE: Record<TallyFreshness["status"], "success" | "warning" | "danger"> = {
  fresh: "success",
  amber: "warning",
  red: "danger",
  never_synced: "danger",
};

const STATUS_LABEL: Record<TallyFreshness["status"], string> = {
  fresh: "Up to date",
  amber: "Stale",
  red: "Very stale",
  never_synced: "Never synced",
};

function formatSyncTimestamp(iso: string | null): string {
  if (!iso) return "Never";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }).format(d);
}

export function DataFreshnessBadge({ className }: { className?: string }) {
  const freshness = useTallyFreshness();

  if (freshness.isLoading) {
    return <span className={className ?? "text-xs text-muted-foreground"}>Checking Tally sync status…</span>;
  }
  if (freshness.isError || !freshness.data) {
    return <span className={className ?? "text-xs text-muted-foreground"}>Tally sync status: not available.</span>;
  }

  const { status, last_successful_sync_at, company } = freshness.data;

  return (
    <span className={className ?? "flex flex-wrap items-center gap-2 text-xs text-muted-foreground"}>
      <Badge variant={STATUS_TONE[status]}>{STATUS_LABEL[status]}</Badge>
      <span>
        Tally data as of {formatSyncTimestamp(last_successful_sync_at)}
        {company && <> · {company}</>}
      </span>
    </span>
  );
}

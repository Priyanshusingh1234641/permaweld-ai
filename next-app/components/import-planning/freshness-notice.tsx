import { SourceBadge } from "@/components/ui/badge";
import { classifyStockTableFreshness, daysSince } from "@/lib/domain/import-planning";

// Shown at the top of every Import Planning tab that reads the SQLite
// `stock` table — never let this data pass as live without this notice.
export function FreshnessNotice({ lastUpdated }: { lastUpdated: string | null }) {
  const kind = classifyStockTableFreshness(lastUpdated);
  const days = lastUpdated ? daysSince(lastUpdated) : null;

  return (
    <div className="flex flex-wrap items-center gap-2 rounded-[var(--radius-control)] border border-border bg-surface-muted px-3 py-2">
      <SourceBadge kind={kind} />
      <p className="text-xs text-muted-foreground">
        {lastUpdated
          ? `Source: SQLite stock snapshot (data/permaweld.db), last updated ${lastUpdated}${days !== null ? ` — ${days} day${days === 1 ? "" : "s"} old` : ""}. This is a separate, periodically-imported table, not the live stock workbook.`
          : "Source: SQLite stock snapshot (data/permaweld.db) — freshness could not be determined."}
      </p>
    </div>
  );
}

"use client";
import * as React from "react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { useDataIngestionStatus, useRefreshDataSource } from "@/hooks/use-data-ingestion";
import type { DataSourceStatus, SourceFreshnessStatus } from "@/types/data-ingestion";
import { describeError } from "@/lib/utils/error";
import { RefreshCw } from "lucide-react";

// Full ISO datetimes (this API's timestamps all come from Python's
// datetime.now(timezone.utc).isoformat()) — lib/utils/format.ts's
// formatLongDate expects a bare date and mis-renders these (see Phase 54's
// PHASE54_LEARNING_OUTCOME_UI_REPORT.md §13 for the confirmed root cause);
// same local workaround used there, not repeated here as a shared-utility
// fix to keep this phase's change surface small.
function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "Never";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }).format(d);
}

const STATUS_TONE: Record<SourceFreshnessStatus, "success" | "warning" | "danger" | "neutral"> = {
  FRESH: "success",
  STALE: "warning",
  FAILED: "danger",
  NOT_AVAILABLE: "neutral",
  NEVER_SYNCED: "neutral",
};

function SourceRow({ source }: { source: DataSourceStatus }) {
  const refresh = useRefreshDataSource();
  const [error, setError] = React.useState<string | null>(null);

  async function handleRefresh() {
    setError(null);
    try {
      await refresh.mutateAsync(source.source_id);
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <li className="rounded-[var(--radius-control)] border border-border p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <p className="text-sm font-medium text-foreground">{source.display_name}</p>
          <Badge variant={STATUS_TONE[source.status]}>{source.status.replace(/_/g, " ")}</Badge>
        </div>
        <Button size="sm" variant="outline" onClick={handleRefresh} disabled={refresh.isPending}>
          {refresh.isPending ? "Refreshing…" : "Refresh"}
        </Button>
      </div>
      <p className="mt-1 text-xs text-muted-foreground">
        {source.path} · {source.last_record_count ?? "—"} record(s) · last successful refresh {formatTimestamp(source.last_successful_refresh_at)}
        {source.last_change_detected_at && <> · change detected {formatTimestamp(source.last_change_detected_at)}</>}
        {source.population_linked && <> · linked to customer identity</>}
        {source.accounts_cache_linked && <> · also refreshes legacy P&amp;L/GST/Salary cache</>}
      </p>
      {source.last_error && <p className="mt-1 text-xs text-danger">{source.last_error}</p>}
      {error && <p className="mt-1 text-xs text-danger">{error}</p>}
    </li>
  );
}

// Phase 55 — a small, self-contained freshness/refresh status section for
// the Command Center. Self-contained (own Card, own query) so it degrades
// independently, matching every other Command Center section's own
// convention (see BusinessIntelligencePanel/BusinessAiChatPanel just
// above it). md-only by virtue of the page's own <RequireRole
// allow={["md"]}> wrapper — no extra role gate needed here.
export function DataFreshnessPanel() {
  const status = useDataIngestionStatus();
  const refreshAll = useRefreshDataSource();
  const [allError, setAllError] = React.useState<string | null>(null);

  async function handleRefreshAll() {
    setAllError(null);
    try {
      await refreshAll.mutateAsync(undefined);
    } catch (err) {
      setAllError(describeError(err).description);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <RefreshCw className="size-4" /> Data Freshness
        </CardTitle>
        {/* Updated 2026-12-06. This used to say "behind Sales,
            Outstanding, Stock, Tender, and Customer 360", which stopped
            being true when the sales, billing, outstanding and stock
            Excel registers were archived and removed from the monitored
            source registry (see fastapi_service/services/data_ingestion.py
            and reference/EXCEL_REMOVAL_INVENTORY.md). Those four now come
            from the live Tally sync, whose own freshness is shown on each
            page that uses it rather than here. */}
        <CardDescription>
          Change detection for this app&apos;s own quotation and tender files — content-hash based, never
          file-modification-time alone. A refresh only replaces served data after it validates successfully; a malformed
          or missing source never overwrites the last known good data. Sales, outstanding and stock come from the live
          Tally sync and are not file-based; their freshness is shown on each page alongside the figures themselves.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div className="mb-3">
          <Button size="sm" variant="outline" onClick={handleRefreshAll} disabled={refreshAll.isPending}>
            {refreshAll.isPending ? "Refreshing all…" : "Refresh All Sources"}
          </Button>
          {allError && <p className="mt-2 text-xs text-danger">{allError}</p>}
        </div>
        {status.isLoading && <SectionSkeleton rows={3} />}
        {status.isError && <ErrorState description="Could not load data source freshness status." onRetry={() => status.refetch()} />}
        {status.data && (
          <ul className="space-y-2">
            {status.data.sources.map((source) => (
              <SourceRow key={source.source_id} source={source} />
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

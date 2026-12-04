"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Button } from "@/components/ui/button";
import { CardSkeleton } from "@/components/shared/state-views";
import { MetricCard } from "@/components/dashboard/metric-card";
import { Reveal } from "@/components/motion/stagger";
import { TALLY_ROLES } from "@/lib/domain/roles";
import { useLiveSyncStatus, useLiveSyncTodaySummary, useRunLiveSyncMutation } from "@/hooks/use-live-sync";
import { formatCompactInr, formatLongDate, formatNumber } from "@/lib/utils/format";
import { DataFreshnessBadge } from "@/components/shared/data-freshness-badge";

// Port of web/src/pages/LiveSync.tsx ("Sync" in the approved nav) —
// md-only (server/src/routes/liveSync.routes.ts). Batch 2 (2026-12-02)
// — "Run Sync Now" now triggers the real tallyIngestion/stockMasterSync
// jobs plus a real analytics-store rebuild (see fastapi_service/routers/
// live_sync.py's own module docstring); status/alerts/today's figures
// all come from the real, Tally-synced store, never the old Excel
// pipeline. A `null` figure renders as "Not available" via MetricCard.
function TallySyncContent() {
  usePageHeader("Sync", "Runs the real Tally sync and shows alerts from the synced data");
  const status = useLiveSyncStatus();
  const summary = useLiveSyncTodaySummary();
  const sync = useRunLiveSyncMutation();

  return (
    <div className="ai-workspace">
      {/* Added 2026-12-04 — replaces this page's own ad hoc freshness
          line with the shared, color-coded badge (amber/red thresholds +
          company name) every other Tally-data page now uses. No period
          selector here — this page is inherently "right now"
          (today's figures, a one-shot "Run Sync Now" action), not a
          reporting view over a range. */}
      <div className="mb-3">
        <DataFreshnessBadge />
      </div>

      <Button onClick={() => sync.mutate()} disabled={sync.isPending} className="mb-4">
        {sync.isPending ? "Syncing…" : "Run Sync Now"}
      </Button>
      {sync.data && (
        <p className="mb-4 text-sm text-muted-foreground">
          {sync.data.status === "success" ? "Sync complete!" : `Sync error: ${sync.data.error}`}
        </p>
      )}
      {sync.isError && <p className="mb-4 text-sm text-danger">Sync failed — try again.</p>}

      {summary.isLoading && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <CardSkeleton key={i} variant="shimmer" />
          ))}
        </div>
      )}
      {summary.data && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <Reveal index={0}>
            <MetricCard
              label="Today's Revenue"
              value={summary.data.today_revenue != null ? formatCompactInr(summary.data.today_revenue) : null}
              numericValue={summary.data.today_revenue}
              formatValue={formatCompactInr}
              tone="success"
            />
          </Reveal>
          <Reveal index={1}>
            <MetricCard
              label="Today's Transactions"
              value={summary.data.today_txns != null ? formatNumber(summary.data.today_txns) : null}
              numericValue={summary.data.today_txns}
              formatValue={formatNumber}
            />
          </Reveal>
          <Reveal index={2}>
            <MetricCard
              label="Total Outstanding"
              value={summary.data.total_outstanding != null ? formatCompactInr(summary.data.total_outstanding) : null}
              numericValue={summary.data.total_outstanding}
              formatValue={formatCompactInr}
              tone="warning"
            />
          </Reveal>
          <Reveal index={3}>
            <MetricCard
              label="USD/INR"
              value={null}
              unavailableLabel="Not available"
            />
          </Reveal>
        </div>
      )}

      {status.data && status.data.alerts.length > 0 && (
        <div className="mt-6">
          <h3 className="font-display mb-2 text-sm font-semibold text-foreground">
            Live Alerts ({status.data.critical_count} critical, {status.data.high_count} high)
          </h3>
          <div className="space-y-2">
            {status.data.alerts.map((a, i) => (
              <Reveal key={i} index={i}>
                <div className="rounded-[var(--radius-control)] border border-warning/40 bg-warning-soft px-4 py-2 text-sm text-foreground/80">
                  <span className="mr-2 rounded-full bg-surface px-2 py-0.5 text-xs font-semibold text-foreground">{a.priority}</span>
                  {a.message}
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      )}

      {status.data?.sync_status?.jobs && (
        <div className="mt-6 grid grid-cols-1 gap-2 text-sm sm:grid-cols-2">
          {Object.entries(status.data.sync_status.jobs).map(([name, info]) => (
            <div key={name} className="rounded-[var(--radius-control)] border border-border p-3">
              {name}:{" "}
              <b className={info.status === "success" ? "text-success" : info.status === "running" ? "text-warning" : "text-danger"}>
                {info.status ?? "Never run"}
              </b>
              {info.completed_at && <span className="ml-2 text-xs text-muted-foreground">{formatLongDate(info.completed_at)}</span>}
            </div>
          ))}
        </div>
      )}
      <p className="mt-4 text-xs text-muted-foreground">Last sync: {status.data?.last_sync === "Never" ? "Never" : status.data?.last_sync}</p>
    </div>
  );
}

export default function TallySyncPage() {
  return (
    <RequireRole allow={TALLY_ROLES}>
      <TallySyncContent />
    </RequireRole>
  );
}
